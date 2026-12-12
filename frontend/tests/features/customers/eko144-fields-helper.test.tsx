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

// R-02 (review round 1): a disabled fieldset makes focus() a no-op, so without a check the paste
// would land in whatever field had focus before and the test would fail later at the wrong field.
function DisabledAfterOther() {
  const [other, setOther] = useState("poprzednie");
  return (
    <>
      <label>
        Inne
        <input value={other} onChange={(event) => {
            setOther(event.target.value);
          }} />
      </label>
      <fieldset disabled>
        <label>
          Miejscowość
          <input name="town" defaultValue="Kraków" />
        </label>
      </fieldset>
      <label>
        Tylko odczyt
        <input readOnly name="code" value="X1" />
      </label>
    </>
  );
}

describe("EKO-1-44 R-02: helpers refuse a field that cannot take the value", () => {
  it("replace into a field of a disabled fieldset throws naming that field and leaves the focused field unchanged", async () => {
    const user = userEvent.setup({ delay: null });
    render(<DisabledAfterOther />);
    screen.getByLabelText("Inne").focus();

    await expect(replace(user, screen.getByLabelText("Miejscowość"), "Lublin")).rejects.toThrow(
      /Miejscowość/,
    );

    expect(screen.getByLabelText("Inne")).toHaveValue("poprzednie");
    expect(screen.getByLabelText("Miejscowość")).toHaveValue("Kraków");
  });

  it("enter into a field of a disabled fieldset throws naming that field and leaves the focused field unchanged", async () => {
    const user = userEvent.setup({ delay: null });
    render(<DisabledAfterOther />);
    screen.getByLabelText("Inne").focus();

    await expect(enter(user, screen.getByLabelText("Miejscowość"), "Lublin")).rejects.toThrow(
      /Miejscowość/,
    );

    expect(screen.getByLabelText("Inne")).toHaveValue("poprzednie");
  });

  it("replace into a read-only field throws naming that field", async () => {
    const user = userEvent.setup({ delay: null });
    render(<DisabledAfterOther />);

    await expect(replace(user, screen.getByLabelText("Tylko odczyt"), "Y2")).rejects.toThrow(
      /Tylko odczyt/,
    );

    expect(screen.getByLabelText("Tylko odczyt")).toHaveValue("X1");
  });
});
