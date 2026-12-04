import {
  defineRailway,
  github,
  group,
  postgres,
  preserve,
  project,
  service,
} from "railway/iac";

const repository = "Talal16/-coffee-feedback-intelligence";

export default defineRailway((ctx) => {
  const production = ctx.environment === "production";
  const db = postgres("cfi-postgres");
  const rootSource = github(repository, { branch: "main" });
  const dashboardSource = github(repository, {
    branch: "main",
    rootDirectory: "apps/dashboard",
  });
  const portalSource = github(repository, {
    branch: "main",
    rootDirectory: "apps/customer-portal",
  });

  // Secrets are provisioned by the owner in Railway before applying this plan.
  // preserve() deliberately prevents IaC from overwriting or printing their values.
  const backendEnvironment = {
    APP_ENV: "production",
    DATABASE_URL: db.env.DATABASE_URL,
    CFI_TENANT_API_KEYS: preserve(),
    CFI_WEBHOOK_SECRETS: preserve(),
    CFI_OUTBOUND_WEBHOOK_MASTER_KEY: preserve(),
    CFI_RATE_LIMIT_SECRET: preserve(),
    CFI_API_RATE_LIMIT_PER_MINUTE: "300",
    CFI_METRICS_ENABLED: "false",
    CFI_EXTERNAL_AI_ENABLED: "false",
    AI_PROVIDER: "none",
    GEMINI_API_KEY: preserve(),
    GEMINI_MODEL: "gemini-2.5-flash",
    OPENAI_API_KEY: preserve(),
    OPENAI_MODEL: "gpt-4o-mini",
    CFI_PUBLIC_BASE_URL: preserve(),
    CFI_CUSTOMER_PORTAL_BASE_URL: preserve(),
    CFI_CORS_ORIGINS: preserve(),
  };

  const api = service("cfi-api", {
    source: rootSource,
    preDeploy: "alembic upgrade head",
    healthcheck: "/api/v1/health/ready",
    healthcheckTimeout: 120,
    replicas: production ? 1 : 1,
    env: backendEnvironment,
  });

  const worker = service("cfi-worker", {
    source: rootSource,
    start: "cfi-worker --poll-seconds 3",
    env: backendEnvironment,
  });

  const dashboard = service("cfi-dashboard", {
    source: dashboardSource,
    env: {
      VITE_CFI_API_URL: preserve(),
    },
  });

  const customerPortal = service("cfi-customer-portal", {
    source: portalSource,
    env: {
      VITE_CFI_API_URL: preserve(),
    },
  });

  return project("coffee-feedback-intelligence", {
    resources: [
      group("Backend", [db, api, worker]),
      group("Customer Experience", [dashboard, customerPortal]),
    ],
  });
});
