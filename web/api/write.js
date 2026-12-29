import {
  addJiraComment,
  commentGitHubIssue,
  createGitHubIssue,
  createJiraIssue,
  readJsonBody,
  verifyPasscode,
} from './_lib/clients.js'

export default async function handler(req, res) {
  if (req.method !== 'POST') return res.status(405).json({ error: 'Method not allowed' })
  let body
  try {
    body = await readJsonBody(req)
  } catch {
    return res.status(400).json({ error: 'Invalid JSON body' })
  }

  const check = verifyPasscode(body?.passcode)
  if (!check.ok) return res.status(check.status).json({ error: check.error })

  const action = String(body?.action || '').trim()
  const payload = body?.payload || {}

  try {
    if (action === 'github_create_issue') {
      if (!String(payload.title || '').trim()) return res.status(400).json({ error: 'Title is required' })
      return res.status(200).json({ ok: true, action, result: await createGitHubIssue(payload) })
    }
    if (action === 'github_comment_issue') {
      if (!payload.number || !String(payload.body || '').trim()) {
        return res.status(400).json({ error: 'Issue number and comment body are required' })
      }
      return res.status(200).json({ ok: true, action, result: await commentGitHubIssue(payload) })
    }
    if (action === 'jira_create_issue') {
      if (!String(payload.summary || '').trim()) return res.status(400).json({ error: 'Summary is required' })
      return res.status(200).json({ ok: true, action, result: await createJiraIssue(payload) })
    }
    if (action === 'jira_add_comment') {
      if (!String(payload.issue_key || '').trim() || !String(payload.body || '').trim()) {
        return res.status(400).json({ error: 'Issue key and comment body are required' })
      }
      return res.status(200).json({ ok: true, action, result: await addJiraComment(payload) })
    }
    return res.status(400).json({ error: `Unsupported write action: ${action}` })
  } catch (err) {
    return res.status(502).json({ error: err.message || 'Write action failed' })
  }
}
