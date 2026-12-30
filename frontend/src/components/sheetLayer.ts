import { createContext, useContext, useEffect, useRef, type KeyboardEvent, type RefObject } from "react";

interface SheetLayer {
  // The form's own "Anuluj", when it has one: Escape acts as it.
  cancel?: (() => void) | undefined;
  // Whether the form holds typed input: Escape then leaves the sheet open.
  holdsInput: boolean;
}

interface RegisteredLayer extends SheetLayer {
  form: HTMLFormElement | null;
}

// The layers mounted inside one side sheet; null outside a sheet.
export type SheetLayers = Set<{ current: RegisteredLayer }>;
export const SheetLayersContext = createContext<SheetLayers | null>(null);

// The browser's cancellable close request with no key acts as Escape in the sheet's layers
// (EKO-3-14 D-5): the focused layer's "Anuluj" if it has one, else the sheet stays while any layer
// holds typed input; so does a keyboard Escape no form handled (D-6). True when a layer took the
// request, so the sheet stays.
export function layerTakesCloseRequest(layers: SheetLayers): boolean {
  // A layer the screen has hidden is not one the user can close or see text in (EKO-4-13).
  const all = Array.from(layers, (entry) => entry.current).filter(
    (layer) => !layer.form?.closest("[hidden]"),
  );
  const active = document.activeElement;
  const focused = all.find((layer) => active !== null && layer.form?.contains(active) === true);
  if (focused?.cancel !== undefined) {
    focused.cancel();
    return true;
  }
  return all.some((layer) => layer.holdsInput);
}

// A form inside a side sheet is one of its layers: Escape there closes only that layer and never
// discards typed text (EKO-3-14 D-3); a prevented keydown is one the sheet leaves alone. Outside a
// sheet it does nothing.
export function useSheetLayer(layer: SheetLayer): [
  RefObject<HTMLFormElement | null>,
  (event: KeyboardEvent<HTMLElement>) => void,
] {
  const layers = useContext(SheetLayersContext);
  const formRef = useRef<HTMLFormElement>(null);
  const entry = useRef<RegisteredLayer>({ ...layer, form: null });
  useEffect(() => {
    entry.current = { ...layer, form: formRef.current };
  });
  useEffect(() => {
    if (layers === null) {
      return;
    }
    const registered = entry;
    layers.add(registered);
    return () => {
      layers.delete(registered);
    };
  }, [layers]);
  const onKeyDown = (event: KeyboardEvent<HTMLElement>) => {
    if (layers === null || event.key !== "Escape" || event.defaultPrevented) {
      return;
    }
    if (layer.cancel !== undefined) {
      event.preventDefault();
      layer.cancel();
    } else if (layer.holdsInput) {
      event.preventDefault();
    }
  };
  return [formRef, onKeyDown];
}
