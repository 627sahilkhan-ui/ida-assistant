import { MCP_TOOLS } from './_lib/registry.js'

export default function handler(req, res) {
  if (req.method !== 'GET') return res.status(405).json({ error: 'Method not allowed' })
  const server = (req.query?.server || '').toString().trim().toLowerCase()
  const filtered = server ? MCP_TOOLS.filter((t) => t.server === server) : MCP_TOOLS
  res.status(200).json({ total: filtered.length, tools: filtered })
}
