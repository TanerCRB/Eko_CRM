import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { beforeAll, describe, expect, it } from "vitest";
import { enter, replace } from "../../support/customers-fields";
import { warmCustomerScreens } from "../../support/customers-warm";

// EKO-1-44: the shared field helpers put exactly the intended value into a controlled field, so the
// lighter entry (focus and paste, no pointer sequence) cannot silently append to or lose a value.

beforeAll(warmCustomerScreens);

function Controlled({ initial }: { initial: string }) {
  const [value, setValue] = useState(initial);
  return (
    <>
      <label>
        Pole
        <input value={value} onChange={(event) => {
            setValue(event.target.value);
          }} />
      </label>
      <p data-testid="state">{value}</p>
    </>
  );
}

describe("EKO-1-44: customer test field helpers", () => {
  it("replace puts the new value over the old one, in the field and in the component state", async () => {
    const user = userEvent.setup({ delay: null });
    render(<Controlled initial="stara wartość" />);

    await replace(user, screen.getByLabelText("Pole"), "nowa");

    expect(screen.getByLabelText("Pole")).toHaveValue("nowa");
    expect(screen.getByTestId("state")).toHaveTextContent(/^nowa$/);
  });

  it("replace with an empty value empties the field and the state", async () => {
    const user = userEvent.setup({ delay: null });
    render(<Controlled initial="coś" />);

    await replace(user, screen.getByLabelText("Pole"), "");

    expect(screen.getByLabelText("Pole")).toHaveValue("");
    expect(screen.getByTestId("state")).toBeEmptyDOMElement();
  });

  it("enter puts the value into an empty field and leaves that field focused", async () => {
    const user = userEvent.setup({ delay: null });
    render(<Controlled initial="" />);

    await enter(user, screen.getByLabelText("Pole"), "Gospodarstwo Zażółć");

    expect(screen.getByLabelText("Pole")).toHaveValue("Gospodarstwo Zażółć");
    expect(screen.getByLabelText("Pole")).toHaveFocus();
  });

  it("a second replace over a replaced value still leaves only the last value", async () => {
    const user = userEvent.setup({ delay: null });
    render(<Controlled initial="a" />);
    const field = screen.getByLabelText("Pole");

    await replace(user, field, "pierwsza");
    await replace(user, field, "druga");

    expect(field).toHaveValue("druga");
    expect(screen.getByTestId("state")).toHaveTextContent(/^druga$/);
  });
});
