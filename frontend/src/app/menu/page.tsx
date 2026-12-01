import { redirect } from "next/navigation";

/* The three-column green home now lives at "/"; keep old bookmarks working. */
export default function MenuRedirect() {
  redirect("/");
}
