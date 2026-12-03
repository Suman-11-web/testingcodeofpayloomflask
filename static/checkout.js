const button = document.getElementById("pay");
const message = document.getElementById("message");
const order = button.dataset;

button.addEventListener("click", () => {
  if (!window.PaymentGateway?.pay) {
    message.textContent = "PayLoom could not load. Reload this page to try again.";
    return;
  }
  try {
    sessionStorage.setItem("payloom-checkout-order", order.order);
  } catch { /* The callbacks also carry the order ID. */ }
  try {
    window.PaymentGateway.pay({
      apiKey: order.key,
      orderId: order.order,
      title: order.title,
      amount: Number(order.amount),
      onPaid: () => location.assign(order.result),
      onCancel: () => location.assign(order.cancel),
      onStay: () => { message.textContent = "Checkout closed. You can reopen it."; }
    });
  } catch {
    message.textContent = "Could not open PayLoom. Check the gateway key and allowed domain.";
  }
});
