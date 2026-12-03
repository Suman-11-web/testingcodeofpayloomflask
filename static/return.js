// Dashboard redirects can omit order_id. Restore this tab's last checkout.
try {
  const id = sessionStorage.getItem("payloom-checkout-order");
  if (id && /^[a-f0-9]{32}$/.test(id)) {
    const target = new URL(window.location.href);
    target.searchParams.set("order_id", id);
    window.location.replace(target);
  }
} catch { /* Keep the generic result page if storage is unavailable. */ }
