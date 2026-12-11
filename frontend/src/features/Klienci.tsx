import { useCallback, useState } from "react";
import { flushSync } from "react-dom";
import type { CustomerRecord, LikelyDuplicate } from "../api/customers";
import { navigateTo, useLocationPath } from "../routing/location";
import { CustomerDetail } from "./customers/CustomerDetail";
import { CustomerList } from "./customers/CustomerList";
import { NewCustomer } from "./customers/NewCustomer";
import { customerPath, CUSTOMERS_PATH, NEW_CUSTOMER_PATH } from "./customers/paths";

interface Created {
  customer: CustomerRecord;
  likelyDuplicates: LikelyDuplicate[] | null;
}

// The customer a location opens in the sheet over the list; null for the list itself and for the
// new-customer page.
function sheetId(path: string): string | null {
  if (path === NEW_CUSTOMER_PATH || !path.startsWith(`${CUSTOMERS_PATH}/`)) {
    return null;
  }
  const id = path.slice(CUSTOMERS_PATH.length + 1);
  return id === "" ? null : id;
}

// The lazy customers destination: the list, with one customer by its opaque id in a side sheet over
// it (EKO-3-14), and the new customer's full page.
export default function Customers() {
  const path = useLocationPath();
  // In memory only: the record the last create answered and its warning (EKO-3-09), never router
  // state, the location or storage (ADR-0005). Used once, on the screen the create opens.
  const [created, setCreated] = useState<Created | null>(null);
  const [shownPath, setShownPath] = useState(path);
  // Bumped by a successful change in the sheet, so the list behind reads again (C-6).
  const [listRevision, setListRevision] = useState(0);
  // The customer whose sheet just closed, so the list puts focus back on its row (C-8); a fresh
  // object per close, and null once the location moved any other way.
  const [closed, setClosed] = useState<{ id: string } | null>(null);
  // The customer whose sheet was opened from the list's table in this document, so the entry before
  // its sheet is the list (EKO-3-14 D-2). Memory only, never history state or storage (ADR-0005).
  const [openedFromList, setOpenedFromList] = useState<string | null>(null);
  const openFromList = useCallback((opened: string) => {
    setOpenedFromList(opened);
  }, []);
  // Customers whose sheet this screen also showed in an entry not opened from the table (a direct
  // load, the create landing, a link in another sheet): Back may land on that entry instead.
  const [reachedElsewhere, setReachedElsewhere] = useState<ReadonlySet<string>>(() => {
    const first = sheetId(path);
    return new Set(first === null ? [] : [first]);
  });
  if (path !== shownPath) {
    setShownPath(path);
    // Leaving that screen drops the answer, so a later visit reads the customer by id and an edit
    // never starts from values a later edit replaced (EKO-3-09 R-01).
    if (created !== null && shownPath === customerPath(created.customer.id)) {
      setCreated(null);
    }
    const wasOpen = sheetId(shownPath);
    const nowList = path !== NEW_CUSTOMER_PATH && sheetId(path) === null;
    setClosed(wasOpen !== null && nowList ? { id: wasOpen } : null);
    // Moving between the list and that customer's sheet keeps the list entry before the sheet; any
    // other sheet or the new-customer page may have something else before it.
    const nowOpen = sheetId(path);
    if (path === NEW_CUSTOMER_PATH || (nowOpen !== null && nowOpen !== openedFromList)) {
      setOpenedFromList(null);
    }
    if (nowOpen !== null && (shownPath === NEW_CUSTOMER_PATH || wasOpen !== null)) {
      setReachedElsewhere((ids) => new Set(ids).add(nowOpen));
    }
  }

  if (path === NEW_CUSTOMER_PATH) {
    return (
      <NewCustomer
        onCreated={(customer, likelyDuplicates) => {
          // Committed before the location changes, so the next screen already holds the answer.
          flushSync(() => {
            setCreated({ customer, likelyDuplicates });
          });
          navigateTo(customerPath(customer.id));
        }}
      />
    );
  }
  const id = sheetId(path);
  const answer = id !== null && created?.customer.id === id ? created : null;
  // The list keeps its place in the tree whether or not a sheet is open, so its term, filter,
  // owner and selection stay in its memory while the sheet opens and closes.
  return (
    <>
      <CustomerList revision={listRevision} focusAfterClose={closed} onOpen={openFromList} />
      {id === null ? null : (
        <CustomerDetail
          key={id}
          id={id}
          created={answer?.customer ?? null}
          createdDuplicates={answer?.likelyDuplicates ?? null}
          onClose={() => {
            navigateTo(CUSTOMERS_PATH);
          }}
          onCloseRequest={() => {
            // Going back leaves no sheet entry ahead of the list, so the next Back leaves the screen.
            if (openedFromList === id && !reachedElsewhere.has(id)) {
              window.history.back();
            } else {
              navigateTo(CUSTOMERS_PATH);
            }
          }}
          onChanged={() => {
            setListRevision((last) => last + 1);
          }}
        />
      )}
    </>
  );
}
