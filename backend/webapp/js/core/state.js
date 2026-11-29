// Single shared object for session + navigation state.
// Import it and read/write properties: state.account, state.token ...
export const state = {
  token: "",
  account: undefined,
  grants: [],
  consumerMode: false,
  support: false,
  current: "",      // current dashboard view
  revision: 0,      // bumps on every navigation so stale async work can stop
  release: () => {}, // cleanup for the page currently on screen
  navigate: null,   // set by the dashboard: navigate(view)
  navItems: [],     // set by the dashboard: [[view, label], ...]
};

export const allowed = grant => state.account?.role === "superadmin" || state.grants.includes(grant);
export const sysAdmin = () => state.account?.role === "superadmin";
