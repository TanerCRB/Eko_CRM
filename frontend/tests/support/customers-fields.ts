import { act } from "@testing-library/react";
import type { UserEvent } from "@testing-library/user-event";

// EKO-1-44: the customer screens' tests enter a whole value the way a paste does. The field is
// focused directly instead of clicked: the click's pointer sequence (a dozen events, each flushed
// through `act`, plus computed-style reads) is the larger share of a field's cost and no customer
// test asserts on it, which is what stretches the form tests past 5 s on a busy host.
export async function enter(user: UserEvent, field: HTMLElement, value: string) {
  act(() => {
    field.focus();
  });
  assertEditable(field);
  await user.paste(value);
}

// focus() is a no-op on a disabled control, and paste writes to whatever holds focus; without this
// a form left disabled by a regression would fail later, at an unrelated field (R-02).
function assertEditable(field: HTMLElement) {
  const text = field instanceof HTMLInputElement || field instanceof HTMLTextAreaElement;
  if (document.activeElement === field && !(text && field.readOnly)) {
    return;
  }
  const label =
    text || field instanceof HTMLSelectElement ? field.labels?.[0]?.textContent : undefined;
  const name = field.getAttribute("aria-label") ?? label ?? field.getAttribute("name") ?? field.tagName;
  throw new Error(`Field "${name.trim()}" is not editable (disabled, read-only or not focusable)`);
}

// Replaces a field's whole value the way a user does: select it all, then paste over it.
export async function replace(user: UserEvent, field: HTMLElement, value: string) {
  if (value === "") {
    await user.clear(field);
    return;
  }
  act(() => {
    field.focus();
    if (field instanceof HTMLInputElement || field instanceof HTMLTextAreaElement) {
      field.select();
    }
  });
  assertEditable(field);
  await user.paste(value);
}
