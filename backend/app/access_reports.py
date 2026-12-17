"""Access report engine: renders an office report layout (app/_data/reports/<name>.json, built from the
office front end's SaveAsText export) over website rows, the way Access prints it.

- every section and control is placed at its original geometry (twips -> px), with its font, alignment,
  colors, borders and Format;
- control sources are Access expressions (`="Phone: " & [CustPhone]`, IIf, Nz, Format, Sum ...),
  evaluated with VBA Null semantics;
- grouping/sorting follows the report's Sorting and Grouping levels (group headers/footers, aggregates
  over the group, ForceNewPage), and the output is paginated on Letter paper with page header/footer and
  [Page] / [Pages];
- each report's VBA code-behind (Report_Open / section Format events) is ported as a hook.

Pure Python; no database access here (report_data.py supplies the rows)."""
from __future__ import annotations

import html
import json
import math
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any, Callable

LAYOUT_DIR = Path(__file__).resolve().parent / "_data" / "reports"
PAGE_W, PAGE_H, MARGIN = 816, 1056, 24          # Letter at 96 dpi, 0.25" margins (the reports are 8" wide)


class NameError_(Exception):
    """An unknown function / field: Access shows #Name? / #Error."""


# ======================================================================================== expressions
_TOKEN = re.compile(r"""
    (?P<ws>\s+)
  | (?P<str>"(?:[^"]|"")*")
  | (?P<date>\#[^#]+\#)
  | (?P<num>\d+\.\d*|\.\d+|\d+)
  | (?P<ref>\[[^\]]*\](?:\s*[!.]\s*\[[^\]]*\])*)
  | (?P<op><>|<=|>=|[-+*/\\^&=<>(),!.])
  | (?P<id>[A-Za-z_][A-Za-z0-9_]*)
""", re.X)


def tokenize(src: str) -> list[tuple[str, str]]:
    out, i = [], 0
    while i < len(src):
        m = _TOKEN.match(src, i)
        if not m:
            raise NameError_(f"cannot read {src[i:i + 20]!r}")
        i = m.end()
        kind = m.lastgroup
        if kind == "ws":
            continue
        out.append((kind, m.group(kind)))
    return out


class Parser:
    """Recursive-descent parser for Access expressions -> nested tuples."""

    def __init__(self, src: str):
        self.t = tokenize(src)
        self.i = 0

    def peek(self, k=0):
        j = self.i + k
        return self.t[j] if j < len(self.t) else ("eof", "")

    def take(self):
        tok = self.peek()
        self.i += 1
        return tok

    def kw(self, word):
        k, v = self.peek()
        if k == "id" and v.lower() == word:
            self.i += 1
            return True
        return False

    def op(self, sym):
        k, v = self.peek()
        if k == "op" and v == sym:
            self.i += 1
            return True
        return False

    def parse(self):
        e = self.or_()
        if self.peek()[0] != "eof":
            raise NameError_(f"unexpected {self.peek()[1]!r}")
        return e

    def or_(self):
        e = self.and_()
        while self.kw("or"):
            e = ("or", e, self.and_())
        return e

    def and_(self):
        e = self.not_()
        while self.kw("and"):
            e = ("and", e, self.not_())
        return e

    def not_(self):
        if self.kw("not"):
            return ("not", self.not_())
        return self.cmp()

    def cmp(self):
        e = self.cat()
        while True:
            k, v = self.peek()
            if k == "op" and v in ("=", "<>", "<", ">", "<=", ">="):
                self.i += 1
                e = ("cmp", v, e, self.cat())
            elif k == "id" and v.lower() == "is":
                self.i += 1
                neg = self.kw("not")
                if not self.kw("null"):
                    raise NameError_("Is without Null")
                e = ("isnull", e, neg)
            elif k == "id" and v.lower() == "like":
                self.i += 1
                e = ("like", e, self.cat())
            else:
                return e

    def cat(self):
        e = self.add()
        while self.op("&"):
            e = ("cat", e, self.add())
        return e

    def add(self):
        e = self.mod()
        while True:
            if self.op("+"):
                e = ("+", e, self.mod())
            elif self.op("-"):
                e = ("-", e, self.mod())
            else:
                return e

    def mod(self):
        e = self.idiv()
        while self.kw("mod"):
            e = ("mod", e, self.idiv())
        return e

    def idiv(self):
        e = self.mul()
        while self.op("\\"):
            e = ("idiv", e, self.mul())
        return e

    def mul(self):
        e = self.unary()
        while True:
            if self.op("*"):
                e = ("*", e, self.unary())
            elif self.op("/"):
                e = ("/", e, self.unary())
            else:
                return e

    def unary(self):
        if self.op("-"):
            return ("neg", self.unary())
        if self.op("+"):
            return self.unary()
        return self.pow_()

    def pow_(self):
        e = self.primary()
        while self.op("^"):
            e = ("^", e, self.primary())
        return e

    def primary(self):
        k, v = self.take()
        if k == "num":
            return ("lit", float(v) if "." in v else int(v))
        if k == "str":
            return ("lit", v[1:-1].replace('""', '"'))
        if k == "date":
            return ("lit", _cdate(v.strip("#")))
        if k == "ref":
            parts = [p.strip()[1:-1] for p in re.split(r"\s*[!.]\s*(?=\[)", v)]
            return ("ref", parts)
        if k == "op" and v == "(":
            e = self.or_()
            if not self.op(")"):
                raise NameError_("missing )")
            return e
        if k == "id":
            low = v.lower()
            if low == "null":
                return ("lit", None)
            if low in ("true", "yes"):
                return ("lit", True)
            if low in ("false", "no"):
                return ("lit", False)
            if self.op("("):
                args = []
                if not self.op(")"):
                    while True:
                        args.append(self.or_())
                        if self.op(")"):
                            break
                        if not self.op(","):
                            raise NameError_("bad argument list")
                return ("call", v, args)
            return ("ref", [v])
        raise NameError_(f"unexpected {v!r}")


_PARSED: dict[str, Any] = {}


def parse_expr(src: str):
    if src not in _PARSED:
        _PARSED[src] = Parser(src).parse()
    return _PARSED[src]


def _cdate(v):
    if v is None or isinstance(v, datetime):
        return v
    if isinstance(v, date):
        return datetime.combine(v, datetime.min.time())
    for fmt in ("%m/%d/%Y", "%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%m/%d/%Y %H:%M:%S"):
        try:
            return datetime.strptime(str(v), fmt)
        except ValueError:
            pass
    raise NameError_(f"not a date: {v!r}")


def _num(v):
    if v is None:
        return None
    if isinstance(v, bool):
        return -1 if v else 0
    if isinstance(v, (int, float)):
        return v
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, datetime):
        return v
    try:
        return float(str(v).replace(",", "").replace("$", ""))
    except ValueError:
        raise NameError_(f"not a number: {v!r}")


def _str(v) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "True" if v else "False"
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    if isinstance(v, datetime):   # CStr / General Date: the time is shown unless it is midnight (Access keeps whole seconds)
        t = v.replace(microsecond=0)
        return f"{v.month}/{v.day}/{v.year}" + ("" if t.time() == datetime.min.time() else " " + _fmt_date(t, "h:nn:ss AM/PM"))
    if isinstance(v, date):
        return f"{v.month}/{v.day}/{v.year}"
    return str(v)


def round_to_larger(v, places: int):
    """basRoundToLarger: Format(v, "#.##") - half away from zero."""
    if v is None:
        return None
    q = Decimal(1).scaleb(-places)
    # VBA's Format works on the Double's 15 significant digits: -3.2349999999999994 is "-3.235" there, so it rounds to -3.24 (round 59: the shortest repr, 17 digits, rounded it to -3.23)
    return float(Decimal(format(float(v), ".15g")).quantize(q, rounding=ROUND_HALF_UP))


# --- the office helper functions the report expressions call (ported from basMcLabor / basSUBEmployee)
def full_address(name, street, city, state, zip_):
    out = ""
    if name is not None:
        out += f"{name}, "
    if street is not None:
        out += f"{street}, "
    if city is not None:
        out += f"{city}, "
    if state is not None:
        out += f"{state} "
    if zip_ is not None:
        z = str(zip_)
        if len(z) == 5:
            out += z
        elif z[:6].replace("-", "").isdigit():
            out += access_format(z, "00000-0000")
        else:
            out += z
    return out.strip() or None


def company_address(name, street, city, state, zip_, phone, fax, prefix800, three_line=True):
    l1 = "" if name is None else str(name)
    l2 = ""
    if street is not None:
        l2 += f"{street}, "
    if city is not None:
        l2 += f"{city}, "
    if state is not None:
        l2 += f"{state} "
    if zip_ is not None:
        z = str(zip_)
        l2 += z if len(z) == 5 else (access_format(z, "00000-0000") if z[:6].replace("-", "").isdigit() else z)
    l3 = ""
    if phone is not None:
        l3 += ("Phone 1-" if str(phone)[:3] == "800" and prefix800 else "Phone ") + str(phone)
    if fax is not None:
        if l3:
            l3 += "  "
        l3 += ("Fax 1-" if str(fax)[:3] == "800" and prefix800 else "Fax ") + str(fax)
    out = l1
    if l2:
        out = (out + "\n" if out else "") + l2
    if l3:
        out = (out + ("\n" if three_line else ", ") if out else "") + l3
    return out.strip() or None


def employee_convert_last_name(last):
    if last is None:
        return None
    return str(last)[:-2].strip() if str(last).endswith("..") else last


# ============================================================================================ Format
_NAMED_NUM = {"general number": None, "currency": "$#,##0.00;($#,##0.00)", "fixed": "0.00", "standard": "#,##0.00",
              "percent": "0.00%", "scientific": None}
_NAMED_DATE = {"short date": "m/d/yyyy", "medium date": "dd-mmm-yy", "long date": "dddd, mmmm d, yyyy",
               "short time": "hh:nn", "medium time": "h:nn AM/PM", "long time": "h:nn:ss AM/PM"}
_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
_DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def _split_sections(fmt: str) -> list[str]:
    parts, cur, q = [], "", False
    for ch in fmt:
        if ch == '"':
            q = not q
        if ch == ";" and not q:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    parts.append(cur)
    return parts


def _fmt_number(v: float, fmt: str) -> str:
    secs = _split_sections(fmt)
    if v < 0 and len(secs) > 1 and secs[1]:
        sec, v = secs[1], -v
    elif v == 0 and len(secs) > 2 and secs[2]:
        sec = secs[2]
    else:
        sec = secs[0]
        if v < 0 and len(secs) == 1:
            return "-" + _fmt_number(-v, sec)
    # literal tokens and the numeric picture
    lits, pic, i = [], "", 0
    out_tokens = []
    while i < len(sec):
        ch = sec[i]
        if ch == '"':
            j = sec.index('"', i + 1)
            out_tokens.append(("lit", sec[i + 1:j]))
            i = j + 1
            continue
        if ch == "\\" and i + 1 < len(sec):
            out_tokens.append(("lit", sec[i + 1]))
            i += 2
            continue
        if ch in "0#,.%":
            j = i
            while j < len(sec) and sec[j] in "0#,.%":
                j += 1
            out_tokens.append(("pic", sec[i:j]))
            i = j
            continue
        out_tokens.append(("lit", ch))
        i += 1
    pics = [t for t in out_tokens if t[0] == "pic"]
    if not pics:
        return "".join(t[1] for t in out_tokens)
    picture = pics[0][1]
    pct = "%" in picture
    picture = picture.replace("%", "")
    val = v * 100 if pct else v
    int_pic, _, dec_pic = picture.partition(".")
    places = len(dec_pic)
    q = Decimal(str(val)).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP) if places else \
        Decimal(str(val)).quantize(Decimal(1), rounding=ROUND_HALF_UP)
    s_int, _, s_dec = f"{abs(q):f}".partition(".")
    min_int = int_pic.replace(",", "").count("0")
    s_int = s_int.lstrip("0")
    if len(s_int) < min_int:
        s_int = s_int.rjust(min_int, "0")
    if "," in int_pic:
        s_int = f"{int(s_int or '0'):,}" if s_int else ""
    if places:
        min_dec = dec_pic.count("0")
        s_dec = (s_dec + "0" * places)[:places].rstrip("0").ljust(min_dec, "0") if "#" in dec_pic else (s_dec + "0" * places)[:places]
        num = s_int + ("." + s_dec if s_dec or dec_pic.count("0") else ("." if "." in picture and "#" not in dec_pic else ""))
    else:
        num = s_int
    if "." in picture and not places:
        num += "."
    if pct:
        num += "%"
    out, used = "", False
    for kind, t in out_tokens:
        if kind == "pic":
            if not used:
                out += num
                used = True
        else:
            out += t
    return out


def _fmt_date(d: datetime, fmt: str) -> str:
    out, i, prev_hour = "", 0, False
    while i < len(fmt):
        ch = fmt[i]
        if ch == '"':
            j = fmt.index('"', i + 1)
            out += fmt[i + 1:j]
            i = j + 1
            continue
        if ch == "\\" and i + 1 < len(fmt):
            out += fmt[i + 1]
            i += 2
            continue
        for tok in ("AM/PM", "am/pm", "A/P", "a/p"):
            if fmt[i:i + len(tok)] == tok:
                pm = d.hour >= 12
                out += {"AM/PM": "PM" if pm else "AM", "am/pm": "pm" if pm else "am", "A/P": "P" if pm else "A",
                        "a/p": "p" if pm else "a"}[tok]
                i += len(tok)
                break
        else:
            j = i
            while j < len(fmt) and fmt[j].lower() == ch.lower():
                j += 1
            run, low = fmt[i:j], ch.lower()
            n = len(run)
            if low == "d":
                out += [str(d.day), f"{d.day:02d}", _DAYS[d.weekday()][:3], _DAYS[d.weekday()]][min(n, 4) - 1]
            elif low == "m" and prev_hour and n <= 2:
                out += str(d.minute) if n == 1 else f"{d.minute:02d}"
            elif low == "m":
                out += [str(d.month), f"{d.month:02d}", _MONTHS[d.month - 1][:3], _MONTHS[d.month - 1]][min(n, 4) - 1]
            elif low == "y":
                out += f"{d.year % 100:02d}" if n <= 2 else str(d.year)
            elif low == "h":
                h = d.hour % 12 or 12 if "AM/PM" in fmt.upper() or "A/P" in fmt.upper() else d.hour
                out += str(h) if n == 1 else f"{h:02d}"
            elif low == "n":
                out += str(d.minute) if n == 1 else f"{d.minute:02d}"
            elif low == "s":
                out += str(d.second) if n == 1 else f"{d.second:02d}"
            else:
                out += run
            prev_hour = low == "h"
            i = j
            continue
    return out


def access_format(v, fmt: str | None) -> str:
    """VBA Format(value, format) / a control's Format property."""
    if v is None:
        secs = _split_sections(fmt or "")
        return secs[3].strip('"') if len(secs) > 3 else ""
    if not fmt:
        return _str(v)
    low = fmt.lower()
    if isinstance(v, (datetime, date)) or low in _NAMED_DATE or low == "general date":
        try:
            d = _cdate(v)
        except NameError_:
            return _str(v)
        if low == "general date":
            return f"{d.month}/{d.day}/{d.year}" + ("" if d.time() == datetime.min.time() else " " + _fmt_date(d, "h:nn:ss AM/PM"))
        return _fmt_date(d, _NAMED_DATE.get(low, fmt))
    if low in ("yes/no", "true/false", "on/off"):
        if isinstance(v, str):
            try:
                v = float(v)
            except ValueError:
                return v          # VBA: Format("T", "Yes/No") = "T" - text is not converted
        b = bool(v)
        return {"yes/no": ("Yes", "No"), "true/false": ("True", "False"), "on/off": ("On", "Off")}[low][0 if b else 1]
    if isinstance(v, str):
        if re.fullmatch(r"[0@#-]+", fmt) and v.replace("-", "").isdigit():  # e.g. Format(Zip, "00000-0000")
            digits = v.replace("-", "")
            out, k = "", 0
            for ch in fmt:
                if ch in "0@#":
                    out += digits[k] if k < len(digits) else ""
                    k += 1
                else:
                    out += ch
            return out
        try:
            v = float(v)
        except ValueError:
            return v
    if low in _NAMED_NUM:
        if _NAMED_NUM[low] is None:
            return _str(v)
        fmt = _NAMED_NUM[low]
    try:
        return _fmt_number(float(v), fmt)
    except (ValueError, TypeError):
        return _str(v)


# ========================================================================================== evaluate
@dataclass
class EvalCtx:
    row: dict
    group_rows: list[dict]
    forms: dict = field(default_factory=dict)
    page: int = 1
    pages: int = 1
    controls: dict = field(default_factory=dict)     # values of other controls in this section instance
    funcs: dict = field(default_factory=dict)        # report-specific / session functions


def _get(row: dict, name: str):
    if name in row:
        return row[name]
    low = name.lower()
    for k, v in row.items():
        if k.lower() == low:
            return v
    raise KeyError(name)


def evaluate(node, ctx: EvalCtx):
    kind = node[0]
    if kind == "lit":
        return node[1]
    if kind == "ref":
        parts = node[1]
        if len(parts) == 1:
            n = parts[0]
            nl = n.lower()
            if nl == "page":
                return ctx.page
            if nl == "pages":
                return ctx.pages
            if n in ctx.controls:
                return ctx.controls[n]
            try:
                return _get(ctx.row, n)
            except KeyError:
                raise NameError_(n)
        if parts[0].lower() == "forms":
            key = "!".join(parts[1:])
            for k, v in ctx.forms.items():
                if k.lower() == key.lower():
                    return v
            return None
        try:
            return _get(ctx.row, parts[-1])
        except KeyError:
            raise NameError_("!".join(parts))
    if kind == "cat":
        return _str(evaluate(node[1], ctx)) + _str(evaluate(node[2], ctx))
    if kind in ("+", "-", "*", "/", "^", "mod", "idiv"):
        a, b = evaluate(node[1], ctx), evaluate(node[2], ctx)
        if a is None or b is None:
            return None
        if kind == "+" and isinstance(a, str) and isinstance(b, str):
            return a + b
        a, b = _num(a), _num(b)
        if isinstance(a, datetime) and kind in ("+", "-") and not isinstance(b, datetime):
            return a + timedelta(days=b) if kind == "+" else a - timedelta(days=b)
        if isinstance(a, datetime) and isinstance(b, datetime) and kind == "-":
            return (a - b).days
        if kind == "+":
            return a + b
        if kind == "-":
            return a - b
        if kind == "*":
            return a * b
        if kind == "/":
            return a / b
        if kind == "^":
            return a ** b
        if kind == "mod":
            return int(round(a)) % int(round(b))
        return int(a) // int(b)
    if kind == "neg":
        v = evaluate(node[1], ctx)
        return None if v is None else -_num(v)
    if kind == "cmp":
        a, b = evaluate(node[2], ctx), evaluate(node[3], ctx)
        if a is None or b is None:
            return None
        if isinstance(a, bool) or isinstance(b, bool):
            a, b = _num(a), _num(b)
        elif isinstance(a, str) != isinstance(b, str):
            try:
                a, b = _num(a), _num(b)
            except NameError_:
                a, b = _str(a), _str(b)
        elif isinstance(a, str):
            a, b = a.lower(), b.lower()
        op = node[1]
        return {"=": a == b, "<>": a != b, "<": a < b, ">": a > b, "<=": a <= b, ">=": a >= b}[op]
    if kind == "isnull":
        v = evaluate(node[1], ctx)
        return (v is not None) if node[2] else (v is None)
    if kind == "like":
        v, pat = evaluate(node[1], ctx), evaluate(node[2], ctx)
        if v is None or pat is None:
            return None
        rx = "^" + re.escape(str(pat)).replace(r"\*", ".*").replace(r"\?", ".").replace("\\#", r"\d") + "$"
        return re.match(rx, str(v), re.I) is not None
    if kind == "not":
        v = evaluate(node[1], ctx)
        return None if v is None else not bool(v)
    if kind in ("and", "or"):
        a, b = evaluate(node[1], ctx), evaluate(node[2], ctx)
        if kind == "and":
            if a is False or b is False or a == 0 or b == 0:
                return False if not (a is None and b is None) else None
            return None if a is None or b is None else True
        if a or b:
            return True
        return None if a is None or b is None else False
    if kind == "call":
        return _call(node[1], node[2], ctx)
    raise NameError_(kind)


def _aggregate(fn: str, arg, ctx: EvalCtx):
    vals = []
    for r in ctx.group_rows:
        v = evaluate(arg, EvalCtx(r, ctx.group_rows, ctx.forms, ctx.page, ctx.pages, {}, ctx.funcs))
        vals.append(v)
    if fn == "count":
        return len([v for v in vals if v is not None]) if not (arg[0] == "ref" and arg[1] == ["*"]) else len(vals)
    nums = [_num(v) for v in vals if v is not None]
    if not nums:
        return None
    if fn == "sum":
        return sum(nums)
    if fn == "avg":
        return sum(nums) / len(nums)
    if fn == "min":
        return min(nums)
    return max(nums)


def _call(name: str, args: list, ctx: EvalCtx):
    fn = name.lower()
    if fn in ("sum", "count", "avg", "min", "max"):
        if args and args[0] == ("ref", ["*"]):
            return len(ctx.group_rows)
        return _aggregate(fn, args[0], ctx)
    if fn == "iif":
        c = evaluate(args[0], ctx)
        return evaluate(args[1], ctx) if c not in (None, False, 0) else evaluate(args[2], ctx)
    vals = [evaluate(a, ctx) for a in args]
    v0 = vals[0] if vals else None
    if fn == "nz":
        return v0 if v0 is not None else (vals[1] if len(vals) > 1 else "")
    if fn == "isnull":
        return v0 is None
    if fn == "isnumeric":
        try:
            _num(v0)
            return v0 is not None
        except NameError_:
            return False
    if fn == "format":
        return access_format(v0, vals[1] if len(vals) > 1 else None) if v0 is not None else None
    if fn in ("trim", "ltrim", "rtrim", "ucase", "lcase", "len", "left", "right", "mid", "replace", "instr", "cstr"):
        if v0 is None and fn not in ("instr",):
            return None
        s = _str(v0)
        if fn == "trim":
            return s.strip(" ")
        if fn == "ltrim":
            return s.lstrip(" ")
        if fn == "rtrim":
            return s.rstrip(" ")
        if fn == "ucase":
            return s.upper()
        if fn == "lcase":
            return s.lower()
        if fn == "len":
            return len(s)
        if fn == "cstr":
            return s
        if fn == "left":
            return s[:int(vals[1])]
        if fn == "right":
            return s[-int(vals[1]):] if int(vals[1]) else ""
        if fn == "mid":
            start = int(vals[1]) - 1
            return s[start:start + int(vals[2])] if len(vals) > 2 else s[start:]
        if fn == "replace":
            return s.replace(_str(vals[1]), _str(vals[2]))
        if fn == "instr":
            if len(vals) >= 3:
                st, hay, needle = int(vals[0]), _str(vals[1]), _str(vals[2])
                return hay.find(needle, st - 1) + 1
            return _str(vals[0]).find(_str(vals[1])) + 1
    if fn in ("cdbl", "csng", "val"):
        return None if v0 is None else float(_num(v0))
    if fn in ("clng", "cint", "int", "fix"):
        return None if v0 is None else int(math.floor(_num(v0)) if fn == "int" else round(_num(v0)))
    if fn == "abs":
        return None if v0 is None else abs(_num(v0))
    if fn == "round":
        return None if v0 is None else round(_num(v0), int(vals[1]) if len(vals) > 1 else 0)
    if fn == "roundtolarger":
        return round_to_larger(v0, int(vals[1]))
    if fn == "chr":
        return chr(int(v0))
    if fn == "date":
        return datetime.combine(date.today(), datetime.min.time())
    if fn == "now":
        return datetime.now()
    if fn in ("year", "month", "day", "weekday"):
        d = _cdate(v0)
        if d is None:
            return None
        return {"year": d.year, "month": d.month, "day": d.day, "weekday": (d.weekday() + 1) % 7 + 1}[fn]
    if fn == "cdate":
        return _cdate(v0)
    if fn == "fulladdress":
        return full_address(*vals[:5])
    if fn == "companyaddress":
        return company_address(*vals[:7], bool(vals[7]) if len(vals) > 7 else False, bool(vals[8]) if len(vals) > 8 else True)
    if fn == "subemployeeconvertlastname":
        return employee_convert_last_name(v0)
    if fn == "getlogofile":
        return ""  # the logo .png files live on the office drive (gstrcLogoFilesFolder)
    if name in ctx.funcs:
        return ctx.funcs[name](*vals)
    for k, f in ctx.funcs.items():
        if k.lower() == fn:
            return f(*vals)
    raise NameError_(name)


def eval_source(src: str | None, ctx: EvalCtx):
    """A control/grouping source: '=expr' or a bare field name."""
    if src in (None, ""):
        return None
    if src.startswith("="):
        return evaluate(parse_expr(src[1:]), ctx)
    try:
        return _get(ctx.row, src)
    except KeyError:
        if src in ctx.controls:
            return ctx.controls[src]
        raise NameError_(src)


# ============================================================================================ render
Hook = Callable[[dict, EvalCtx, dict], None]  # (controls-by-name, ctx, state)


@dataclass
class Report:
    layout: dict
    hooks: dict[str, Hook] = field(default_factory=dict)   # section name -> Format event port
    on_open: Callable[[dict], None] | None = None           # Report_Open port (gets the layout copy)

    @staticmethod
    def load(name: str) -> dict:
        return json.loads((LAYOUT_DIR / f"{name}.json").read_text(encoding="utf-8"))


def _merged(ctl: dict, defaults: dict) -> dict:
    out = dict(defaults.get(ctl["t"], {}))
    out.update(ctl)
    return out


def _sort_key(v):
    if v is None:
        return (0, "")
    if isinstance(v, bool):
        return (1, int(v))
    if isinstance(v, (int, float, Decimal)):
        return (1, float(v))
    if isinstance(v, (datetime, date)):
        return (1, _cdate(v).timestamp())
    return (2, str(v).lower())


class _Desc:
    def __init__(self, k):
        self.k = k

    def __lt__(self, other):
        return other.k < self.k

    def __eq__(self, other):
        return self.k == other.k


def render(report: Report, rows: list[dict], *, forms: dict | None = None, funcs: dict | None = None,
           title: str = "Report") -> str:
    lay = json.loads(json.dumps(report.layout))
    if report.on_open:
        report.on_open(lay)
    forms = forms or {}
    funcs = funcs or {}
    groups = lay["groups"]
    secs = lay["sections"]
    by_kind = lambda k: [s for s in secs if s["kind"] == k]  # noqa: E731
    rep_hdr = next(iter(by_kind("FormHeader")), None)
    rep_ftr = next(iter(by_kind("FormFooter")), None)
    pg_hdr = next(iter(by_kind("PageHeader")), None)
    pg_ftr = next(iter(by_kind("PageFooter")), None)
    detail = next(iter(by_kind("Section")), None)
    g_hdr = {s["level"]: s for s in by_kind("BreakHeader")}
    g_ftr = {s["level"]: s for s in by_kind("BreakFooter")}

    def gkey(r, lvl):
        try:
            return eval_source(groups[lvl]["source"], EvalCtx(r, [r], forms, funcs=funcs))
        except NameError_:
            return None

    rows = list(rows)
    for lvl in reversed(range(len(groups))):
        rows.sort(key=lambda r, l_=lvl: _Desc(_sort_key(gkey(r, l_))) if groups[l_]["desc"] else _sort_key(gkey(r, l_)))
    keys = [[gkey(r, lvl) for lvl in range(len(groups))] for r in rows]

    # the band sequence: (section, rows for aggregates, row for fields)
    bands: list[tuple[dict, list[dict], dict]] = []
    if rep_hdr and rows:
        bands.append((rep_hdr, rows, rows[0]))
    n = len(rows)

    def span(i, lvl):
        j = i
        while j < n and keys[j][:lvl + 1] == keys[i][:lvl + 1]:
            j += 1
        return rows[i:j]

    for i, r in enumerate(rows):
        first = 0 if i == 0 else next((lv for lv in range(len(groups)) if keys[i][lv] != keys[i - 1][lv]), len(groups))
        for lvl in range(first, len(groups)):
            if lvl in g_hdr:
                bands.append((g_hdr[lvl], span(i, lvl), r))
        if detail:
            bands.append((detail, [r], r))
        nxt = len(groups) if i == n - 1 else next((lv for lv in range(len(groups)) if keys[i + 1][lv] != keys[i][lv]), len(groups))
        if i == n - 1:
            nxt = 0
        for lvl in reversed(range(nxt, len(groups))):
            if lvl in g_ftr:
                start = i
                while start > 0 and keys[start - 1][:lvl + 1] == keys[i][:lvl + 1]:
                    start -= 1
                bands.append((g_ftr[lvl], rows[start:i + 1], r))
    if rep_ftr and rows:
        bands.append((rep_ftr, rows, rows[-1]))

    def instance(sec, grows, row, page, pages, state):
        ctls = [_merged(c, lay.get("defaults", {})) for c in sec["controls"]]
        by_name = {c.get("Name"): c for c in ctls}
        ctx = EvalCtx(row, grows, forms, page, pages, {}, funcs)
        for c in ctls:
            if c["t"] in ("TextBox", "CheckBox", "ComboBox"):
                try:
                    c["value"] = eval_source(c.get("ControlSource"), ctx)
                except NameError_:
                    c["value"] = "#Name?"
                except (ZeroDivisionError, TypeError, ValueError, OverflowError):
                    c["value"] = "#Error"
                if c.get("Name"):
                    ctx.controls[c["Name"]] = c["value"]
        hook = report.hooks.get(sec.get("name") or "")
        visible = sec["visible"]
        if hook:
            res = hook(by_name, ctx, state)
            if res is False:
                visible = False
        return ctls, visible

    def section_html(sec, ctls, top) -> str:
        parts = [f'<div class="sec" style="top:{top}px;height:{sec["h"]}px;'
                 + (f'background:{sec["back"]};' if sec.get("back") and sec["back"] != "#ffffff" else "") + '">']
        hidden = {c.get("Name") for c in ctls if c.get("Visible") == "NotDefault"}
        for c in ctls:
            if c.get("Visible") == "NotDefault" or c.get("parent") in hidden:
                continue
            parts.append(_control_html(c))
        parts.append("</div>")
        return "".join(parts)

    body_h = PAGE_H - 2 * MARGIN
    hdr_h = pg_hdr["h"] if pg_hdr and pg_hdr["visible"] else 0
    ftr_h = pg_ftr["h"] if pg_ftr and pg_ftr["visible"] else 0

    def paginate(pages_total: int) -> list[str]:
        pages: list[list[str]] = [[]]
        y = hdr_h
        state: dict = {}
        page_no = 1
        for sec, grows, row in bands:
            ctls, vis = instance(sec, grows, row, page_no, pages_total, state)
            if not vis or sec["h"] == 0:
                if sec.get("force_new_page") in (1, 3) and y > hdr_h:
                    pages.append([])
                    page_no += 1
                    y = hdr_h
                continue
            if (sec.get("force_new_page") in (1, 3) and y > hdr_h) or y + sec["h"] > body_h - ftr_h:
                pages.append([])
                page_no += 1
                y = hdr_h
                ctls, vis = instance(sec, grows, row, page_no, pages_total, state)
            pages[-1].append(section_html(sec, ctls, y))
            y += sec["h"]
            if sec.get("force_new_page") in (2, 3):
                pages.append([])
                page_no += 1
                y = hdr_h
        if not pages[-1] and len(pages) > 1:
            pages.pop()
        out = []
        for k, content in enumerate(pages, 1):
            first_row = bands[0][2] if bands else {}
            frame = []
            if pg_hdr and pg_hdr["visible"]:
                c, v = instance(pg_hdr, rows, first_row, k, len(pages), {})
                if v:
                    frame.append(section_html(pg_hdr, c, 0))
            if pg_ftr and pg_ftr["visible"]:
                c, v = instance(pg_ftr, rows, first_row, k, len(pages), {})
                if v:
                    frame.append(section_html(pg_ftr, c, body_h - ftr_h))
            out.append('<div class="page"><div class="body" style="width:%dpx">%s%s</div></div>'
                       % (lay["width"], "".join(frame), "".join(content)))
        return out

    first = paginate(1)
    pages_html = paginate(len(first))
    style = (f"@page{{size:letter;margin:0}}body{{margin:0;background:#888}}"
             f".page{{width:{PAGE_W}px;height:{PAGE_H}px;background:#fff;margin:12px auto;position:relative;overflow:hidden;"
             f"box-shadow:0 1px 4px #0006;page-break-after:always}}"
             f".body{{position:absolute;left:{MARGIN}px;top:{MARGIN}px;height:{body_h}px}}"
             ".sec{position:absolute;left:0;right:0}"
             ".c{position:absolute;box-sizing:border-box;overflow:hidden;white-space:pre-wrap;line-height:1.15;"
             "font-family:Calibri,Carlito,'Segoe UI',Arial,sans-serif}"
             "@media print{body{background:#fff}.page{margin:0;box-shadow:none}}")
    if not rows:
        pages_html = ['<div class="page"><div class="body" style="padding:24px;font:14pt Calibri,Arial">There is no data for the report.</div></div>']
    return (f"<!doctype html><html><head><meta charset='utf-8'><title>{html.escape(title)}</title>"
            f"<style>{style}</style></head><body>{''.join(pages_html)}</body></html>")


_BORDER = {"0": "none", "1": "solid", "2": "dashed", "3": "dotted", "4": "dotted", "5": "dashed", "6": "dashed", "7": "dashed", "8": "double"}


def _control_html(c: dict) -> str:
    t = c["t"]
    st = [f"left:{c['x']}px", f"top:{c['y']}px", f"width:{max(c['w'], 0)}px", f"height:{max(c['h'], 0)}px"]
    if t == "Line":
        slant = c.get("LineSlant") == "NotDefault"
        w, h = max(c["w"], 1), max(c["h"], 1)
        bw = int(c.get("BorderWidth", 0) or 0) + 1
        x1, y1, x2, y2 = (0, h, w, 0) if slant else (0, 0, w if c["w"] else 0, h if c["h"] else 0)
        if not c["h"]:
            y1 = y2 = 0
        if not c["w"]:
            x1 = x2 = 0
        return (f'<svg class="c" style="{";".join(st)};overflow:visible" width="{w}" height="{h}">'
                f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{c.get("border") or "#000"}" stroke-width="{bw}"/></svg>')
    border_style = c.get("BorderStyle", c.get("OldBorderStyle", "1" if t in ("Rectangle",) else "0"))
    if t in ("Rectangle",) or border_style not in ("0", None):
        bw = int(c.get("BorderWidth", 0) or 0) + 1
        st.append(f"border:{bw}px {_BORDER.get(str(border_style), 'solid')} {c.get('border') or '#000'}")
    back_style = c.get("BackStyle", "1" if t in ("TextBox", "Rectangle") else "0")
    if back_style != "0" and c.get("back"):
        st.append(f"background:{c['back']}")
    if t == "Rectangle":
        return f'<div class="c" style="{";".join(st)}"></div>'
    if t == "Image":
        return f'<div class="c" style="{";".join(st)}"></div>'
    if t in ("Subreport", "PageBreak"):
        return ""
    fs = c.get("FontSize") or "11"
    st.append(f"font-size:{fs}pt")
    if str(c.get("FontWeight", "400")) not in ("400", "", "None"):
        st.append(f"font-weight:{c['FontWeight']}")
    if c.get("FontItalic") == "NotDefault":
        st.append("font-style:italic")
    if c.get("FontUnderline") == "NotDefault":
        st.append("text-decoration:underline")
    st.append(f"color:{c.get('fore') or '#000'}")
    align = {"1": "left", "2": "center", "3": "right"}.get(str(c.get("TextAlign")), None)
    if t == "Label":
        text = c.get("Caption") or ""
    elif t == "CheckBox":
        text = "☒" if c.get("value") not in (None, False, 0, "0") else "☐"
        align = align or "center"
    else:
        v = c.get("value")
        fmt = c.get("Format")
        if c.get("DecimalPlaces") not in (None, "255") and v is not None and not fmt:
            fmt = "0." + "0" * int(c["DecimalPlaces"]) if int(c["DecimalPlaces"]) else "0"
        text = access_format(v, fmt) if not isinstance(v, str) or fmt else v
        if align is None and isinstance(v, (int, float, Decimal)) and not isinstance(v, bool):
            align = "right"
    if align:
        st.append(f"text-align:{align}")
    if c.get("Vertical") == "NotDefault":
        st.append("writing-mode:vertical-rl")
    return f'<div class="c" data-n="{html.escape(c.get("Name") or "")}" style="{";".join(st)}">{html.escape(text)}</div>'
