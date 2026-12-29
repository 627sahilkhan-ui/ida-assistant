import { getGitHubSnapshot } from './_lib/clients.js'

export default async function handler(req, res) {
  if (req.method !== 'GET') return res.status(405).json({ error: 'Method not allowed' })
  try {
    const data = await getGitHubSnapshot()
    res.status(200).json(data)
  } catch (err) {
    res.status(502).json({ error: err.message || 'Failed to load GitHub data' })
  }
}
