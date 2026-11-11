// Where the site's links point. When the site is served by the gateway these defaults are correct; for a
// standalone deployment set VITE_CONSOLE_URL / VITE_API_DOCS_URL / VITE_GITHUB_URL at build time.
const env = import.meta.env;

export const links = {
  console: (env.VITE_CONSOLE_URL as string | undefined) || "/ui/",
  apiDocs: (env.VITE_API_DOCS_URL as string | undefined) || "/docs",
  github: (env.VITE_GITHUB_URL as string | undefined) || "",
};

export const reportUrl = (profile: "local" | "cloud") =>
  links.github ? `${links.github}/blob/main/bench/results/latest-${profile}.md` : links.console;
