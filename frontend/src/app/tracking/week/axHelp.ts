/* The office's shared Help / Shortcuts buttons: every form's cmdHelp runs =OpenHelpTopics("<help key>") and the forms with a
 * Shortcuts button run =OpenShortcutsForm([Form].[Name]). This Week listens for these events and opens frmHelpTopics /
 * frmShortcuts for that key, so every window uses the office's help text (tblHelpTopics) instead of its own wording. */
export function openHelp(key: string): void {
  window.dispatchEvent(new CustomEvent("ax-open-help", { detail: key }));
}

export function openShortcuts(formName: string): void {
  window.dispatchEvent(new CustomEvent("ax-open-shortcuts", { detail: formName }));
}
