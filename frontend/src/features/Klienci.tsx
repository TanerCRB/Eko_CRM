import { useState } from "react";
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

// The lazy customers destination: list, new customer, and one customer by its opaque id.
export default function Customers() {
  const path = useLocationPath();
  // In memory only: the record the last create answered and its warning (EKO-3-09), never router
  // state, the location or storage (ADR-0005). Used once, on the screen the create opens.
  const [created, setCreated] = useState<Created | null>(null);
  const [shownPath, setShownPath] = useState(path);
  // Leaving that screen drops the answer, so a later visit reads the customer by id and an edit
  // never starts from values a later edit replaced (EKO-3-09 R-01).
  if (path !== shownPath) {
    setShownPath(path);
    if (created !== null && shownPath === customerPath(created.customer.id)) {
      setCreated(null);
    }
  }

  if (path === CUSTOMERS_PATH || path === `${CUSTOMERS_PATH}/`) {
    return <CustomerList />;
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
  const id = path.slice(CUSTOMERS_PATH.length + 1);
  const answer = created?.customer.id === id ? created : null;
  return (
    <CustomerDetail
      key={id}
      id={id}
      created={answer?.customer ?? null}
      createdDuplicates={answer?.likelyDuplicates ?? null}
    />
  );
}
