/** @type {import('next').NextConfig} */

// Защитные заголовки (docs/security/csp.md). CSP включается только в production: dev-сервер Next
// использует eval и веб-сокеты для горячей перезагрузки, под строгой политикой он не запустится.
const isProd = process.env.NODE_ENV === "production";
// Тот же адрес, что в lib/api.ts: пустая строка означает «тот же сайт» (стенд за одним доменом).
const apiUrl = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const apiOrigin = apiUrl ? new URL(apiUrl).origin : "";

const csp = [
  "default-src 'self'",
  // 'unsafe-inline' нужен инлайн-скриптам Next и скрипту темы в layout.tsx; строже — через nonce (см. docs/security/csp.md)
  "script-src 'self' 'unsafe-inline'",
  "style-src 'self' 'unsafe-inline'", // KaTeX и Next ставят атрибуты style
  "img-src 'self' data:",
  "font-src 'self' data:",
  `connect-src 'self' ${apiOrigin}`.trim(),
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "frame-ancestors 'none'",
].join("; ");

const securityHeaders = [
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=(), payment=()" },
  ...(isProd ? [{ key: "Content-Security-Policy", value: csp }] : []),
];

const nextConfig = {
  reactStrictMode: true,
  // Сравнение дизайн-концепций (styles/README.md). Пустое значение нужно явно: незаданную переменную Next не подставляет
  // в код, и сборщик оставил бы концепции в боевой сборке.
  env: { NEXT_PUBLIC_CONCEPT_PREVIEW: process.env.NEXT_PUBLIC_CONCEPT_PREVIEW ?? "" },
  async headers() {
    return [{ source: "/:path*", headers: securityHeaders }];
  },
  // Старые адреса ведут на новые экраны пути: закладки и ссылки из писем не ломаются.
  async redirects() {
    return [
      { source: "/dashboard", destination: "/path", permanent: false },
      { source: "/session", destination: "/path", permanent: false },
      { source: "/training", destination: "/practice", permanent: false },      // «Тренировка» стала «Практикой»
      { source: "/diagnostics", destination: "/placement", permanent: false },
    ];
  },
};

module.exports = nextConfig;
