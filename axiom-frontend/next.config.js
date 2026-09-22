/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // Старые адреса ведут на новые экраны пути: закладки и ссылки из писем не ломаются.
  async redirects() {
    return [
      { source: "/dashboard", destination: "/path", permanent: false },
      { source: "/session", destination: "/path", permanent: false },
      { source: "/diagnostics", destination: "/placement", permanent: false },
    ];
  },
};

module.exports = nextConfig;
