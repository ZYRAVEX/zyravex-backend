// Turns the server's manifest (/workspace/manifest) into client state.
// Nothing about who gets which tab is decided in the browser: the server decides.
import { state } from "../core/state.js";

// Returns true when the user's access changed since the last manifest.
export function applyManifest(manifest) {
  const changed = manifest.version !== state.manifest?.version;
  state.manifest = manifest;
  state.account = manifest.account;
  state.mode = manifest.mode;
  state.tabs = manifest.tabs;
  state.grants = manifest.grants;
  state.support = manifest.support;
  state.consumerMode = manifest.mode === "consumer";
  state.isConsumerAccount = manifest.account.role === "consumer";
  state.maintenance = { ...manifest.maintenance };
  return changed;
}
