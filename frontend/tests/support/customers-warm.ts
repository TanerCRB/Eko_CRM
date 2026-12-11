import { act, cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createElement } from "react";
import { vi } from "vitest";
import { App } from "../../src/App";
import type { CustomerRecord } from "../../src/api/customers";
import { form, register, stored } from "./customers-edit";
import { replace } from "./customers-fields";
import { CUSTOMERS_URL, VOIVODESHIPS_URL, stubCustomerApi } from "./customers-http";

// EKO-1-44: the first render of a customer screen in a fresh test process pays for loading the
// screens, the stylesheet and the form code, and for running all of it cold. Paid inside a test it
// eats that test's one-second waits and its 5 s; paid here, in a hook, it is nobody's assertion
// budget. The waits below have no time of their own: the hook's budget bounds them, and none asserts.
async function until(found: () => unknown) {
  for (let turn = 0; turn < 2000 && !found(); turn += 1) {
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 10));
    });
  }
  if (!found()) {
    throw new Error("the warm-up screen never appeared");
  }
}

const heading = (name: string) => () => screen.queryByRole("heading", { level: 1, name });

async function mountCustomer(record: CustomerRecord) {
  window.history.replaceState(null, "", `/klienci/${record.id}`);
  stubCustomerApi({
    [`GET ${CUSTOMERS_URL}/${record.id}`]: { status: 200, body: record },
    [`GET ${VOIVODESHIPS_URL}`]: { status: 200, body: register },
  });
  render(createElement(App));
  await until(heading(record.name));
  const user = userEvent.setup({ delay: null });
  await user.click(screen.getByRole("button", { name: "Edytuj dane" }));
  await until(heading("Edytuj klienta"));
  return user;
}

function leave() {
  cleanup();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
}

// Opens one customer's detail screen and its edit form, and leaves no stub, mount or URL behind.
export async function warmCustomerScreens() {
  await import("../../src/features/Klienci");
  try {
    const user = await mountCustomer(stored);
    await replace(user, form.name(), `${stored.name} 2`);
  } finally {
    leave();
  }
}
