import { describe, expect, it } from "vitest";
import { richToText } from "./richtext";

describe("richToText", () => {
  it("turns &nbsp; into a space (the Access rich-text box shows it as one)", () => {
    expect(richToText("5445 DTC Company Greenwood Village CO &nbsp;80111")).toBe("5445 DTC Company Greenwood Village CO  80111");
  });
  it("keeps line breaks and drops tags", () => {
    expect(richToText("<div>Line one</div><div>Line &amp; two<br>three</div>")).toBe("Line one\nLine & two\nthree");
  });
  it("decodes numeric entities and leaves unknown ones alone", () => {
    expect(richToText("A&#160;B &#x41; &unknown;")).toBe("A B A &unknown;");
  });
  it("is empty for null and undefined", () => {
    expect(richToText(null)).toBe("");
    expect(richToText(undefined)).toBe("");
  });
});
