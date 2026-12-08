import { useEffect, type RefObject } from "react";
import { navigateTo } from "../../routing/location";
import { CUSTOMERS_PATH } from "./paths";

// "Znajdź klienta" (EKO-1-42): the request to focus the customer search is held in page memory
// only and used once, so it never rides in the location or the history (ADR-0005-C13) and a later
// arrival at the list, Back and Forward included, does not focus it again.
let requested = false;
const takers = new Set<() => void>();

export function findCustomer(path: string): void {
  requested = true;
  for (const take of takers) {
    take();
  }
  // On the list itself only focus moves: pushing it again would add a history entry for nothing.
  if (path !== CUSTOMERS_PATH) {
    navigateTo(CUSTOMERS_PATH);
  }
}

// The list's search field takes a pending request when it appears, or one made while it is shown.
export function useSearchFocusRequest(field: RefObject<HTMLInputElement | null>): void {
  useEffect(() => {
    const take = () => {
      if (requested && field.current !== null) {
        requested = false;
        field.current.focus();
      }
    };
    take();
    takers.add(take);
    return () => {
      takers.delete(take);
    };
  }, [field]);
}
