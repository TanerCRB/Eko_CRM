import { useEffect, type RefObject } from "react";
import { navigateTo } from "../../routing/location";
import { CUSTOMERS_PATH } from "./paths";

// "Znajdź klienta" (EKO-1-42): the request to focus the customer search is held in page memory
// only and used once, so it never rides in the location or the history (ADR-0005-C13) and a later
// arrival at the list, Back and Forward included, does not focus it again.
let requested = false;
const takers = new Set<() => void>();

export function findCustomer(path: string): void {
  const request = () => {
    requested = true;
    for (const take of takers) {
      take();
    }
  };
  // On the list itself only focus moves: pushing it again would add a history entry for nothing.
  if (path === CUSTOMERS_PATH) {
    request();
  } else {
    // Requested only once the page is left: a user who stays has asked for no focus (EKO-4-13).
    navigateTo(CUSTOMERS_PATH, request);
  }
}

// A request not taken by the time the location leaves the list is dropped (R-01), so navigating
// away before the lazy list mounts leaves nothing to focus on a later arrival. The composition root
// passes the path so this runs on every change; routing knows nothing of the request. The live
// location is compared, not `path`: an effect from an earlier render may run after a new request.
export function useSearchFocusExpiry(path: string): void {
  useEffect(() => {
    if (window.location.pathname !== CUSTOMERS_PATH) {
      requested = false;
    }
  }, [path]);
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
