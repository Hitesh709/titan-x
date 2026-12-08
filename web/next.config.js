const path = require('path')

/** @type {import('next').NextConfig} */
const nextConfig = {
  // Frontend is deployed on Vercel; API requests are proxied to the Vercel FastAPI project.
  images: {
    domains: [],
  },
  async headers() {
    return [
      {
        source: '/((?!_next/static|_next/image).*)',
        headers: [
          { key: 'Cache-Control', value: 'no-store, max-age=0, must-revalidate' },
        ],
      },
    ]
  },
  async rewrites() {
    return [
      {
        source: '/api/v1/:path*',
        destination: 'https://titan-x-mymy4.vercel.app/api/v1/:path*',
      },
    ]
  },
  webpack: (config) => {
    config.resolve.alias = {
      ...config.resolve.alias,
      '@': path.join(__dirname),
    }
    return config
  },
}

module.exports = nextConfig
