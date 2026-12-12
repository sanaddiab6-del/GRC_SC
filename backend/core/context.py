from contextvars import ContextVar

focus_folder_id_var = ContextVar("focus_folder_id", default=None)

# Selected tenant (multi-tenancy Phase 3, design §2.1): set per request by
# tenancy.middleware.TenantContextMiddleware after server-side validation, or explicitly by
# background jobs. None means no tenant is selected: no tenant folder is in scope.
selected_tenant_var = ContextVar("selected_tenant", default=None)
