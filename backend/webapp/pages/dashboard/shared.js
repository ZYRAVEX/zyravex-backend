// Helpers shared by every dashboard view.
import { state } from "../../js/core/state.js";
import { api } from "../../js/core/api.js";
import { notify } from "../../js/core/notify.js";
import { refreshNow } from "../../js/services/live.js";

export const consumer = "/consumer/dashboard";
export const admin = "/admin/manage";
export const workflow = "/device-workflow/devices";

// Call the API, then reload the current view and show a success message.
export async function save(path, method, body, message) {
  const view = state.current, stamp = state.revision;
  await api(path, method, body);
  if (state.token && state.current === view && stamp === state.revision) {
    await state.navigate(view);
    refreshNow(); // counts and access may have changed: don't wait for the next poll
    if (state.current === view && state.token) notify(message);
  }
}
