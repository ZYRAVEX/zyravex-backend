// Single shared object for session + navigation state.
// Import it and read/write properties: state.account, state.token ...
export const state = {
  token: "",
  account: undefined,
  manifest: null,        // what the server says this user may see (see /workspace/manifest)
  mode: "",              // "admin" | "consumer" | "staff"
  grants: [],            // task keys granted to the user
  tabs: [],              // [{key, label, badge?}] from the server
  consumerMode: false,   // true while the customer dashboard is active (mode === "consumer")
  isConsumerAccount: false, // the account itself is a customer account
  support: false,
  maintenance: { enabled: false, message: "" },
  outage: false,         // the server can't be reached
  current: "",           // current dashboard view
  revision: 0,           // bumps on every navigation so stale async work can stop
  release: () => {},     // cleanup for the page currently on screen
  navigate: null,        // set by the dashboard: navigate(view)
  rebuildNavigation: null, // set by the dashboard: rebuild the sidebar from state.tabs
  navItems: [],          // set by the dashboard: [[view, label], ...]
};

export const allowed = grant => state.account?.role === "superadmin" || state.grants.includes(grant);
export const sysAdmin = () => state.account?.role === "superadmin";

// True when visitors must see the maintenance/outage page instead of the site.
// Administrators are never blocked by maintenance mode.
export const statusBlocked = () =>
  state.outage || (state.maintenance.enabled && state.account?.role !== "superadmin");
