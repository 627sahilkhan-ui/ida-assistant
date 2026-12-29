import { searchDocs } from './_lib/clients.js'
import { BUNDLED_DOCS } from './_lib/registry.js'

export default function handler(req, res) {
  if (req.method !== 'GET') return res.status(405).json({ error: 'Method not allowed' })
  const q = (req.query?.q || '').toString().trim()
  if (q) {
    return res.status(200).json({ query: q, matches: searchDocs(q) })
  }
  res.status(200).json({ pages: BUNDLED_DOCS })
}
