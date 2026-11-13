// External links. Set VITE_GITHUB_URL at build time once the repository is public.
const env = import.meta.env;
export const links = {
  apiDocs: "/docs",
  github: (env.VITE_GITHUB_URL as string | undefined) || "",
};
