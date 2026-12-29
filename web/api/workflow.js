import { readJsonBody } from './_lib/clients.js'

const DEMO_DIFF = `--- a/calculator.py
+++ b/calculator.py
@@ -1,6 +1,8 @@
 def add(a: float, b: float) -> float:
-    return a - b  # BUG: subtracts instead of adding
+    return a + b
 
 def divide(a: float, b: float) -> float:
-    return a / b  # BUG: missing zero-division guard
+    if b == 0:
+        raise ValueError("Cannot divide by zero")
+    return a / b`

export default async function handler(req, res) {
  if (req.method !== 'POST') return res.status(405).json({ error: 'Method not allowed' })
  let body
  try {
    body = await readJsonBody(req)
  } catch {
    return res.status(400).json({ error: 'Invalid JSON body' })
  }

  const action = String(body?.action || 'plan').toLowerCase()
  const task = String(body?.task || 'Fix add() subtraction bug and divide-by-zero handling in calculator.py').trim()

  if (action === 'plan') {
    return res.status(200).json({
      threadId: 'demo-' + Math.random().toString(36).slice(2, 8),
      task,
      status: 'awaiting_approval',
      approval_status: 'pending',
      attempt: 0,
      plan: [
        { step: 1, title: 'Inspect workspace', detail: 'Read calculator.py and test_calculator.py via Codebase MCP' },
        { step: 2, title: 'Prepare patch', detail: 'Generate unified diff preview for calculator.py' },
        { step: 3, title: 'Human approval', detail: 'Pause before applying edits — awaiting decision' },
        { step: 4, title: 'Coder <-> Tester loop', detail: 'Apply via codebase_write_file and run unittest' },
        { step: 5, title: 'Documenter', detail: 'Generate grounded Markdown summary' },
      ],
      proposed_edits: [
        { path: 'calculator.py', summary: 'Fix add() operator and add divide-by-zero guard', diff_preview: DEMO_DIFF },
      ],
      messages: [
        '[Planner] Gathered 3 context item(s) via Codebase MCP.',
        '[Planner] Planned 5 step(s) and 1 proposed edit(s).',
        '[Approval] Paused before applying edits — awaiting human approval.',
      ],
    })
  }

  if (action === 'reject') {
    return res.status(200).json({
      task,
      status: 'rejected',
      approval_status: 'rejected',
      attempt: 0,
      files_changed: [],
      test_results: null,
      messages: [
        '[Planner] Gathered 3 context item(s) via Codebase MCP.',
        '[Approval] Edits rejected by human checkpoint — zero files modified.',
        '[Documenter] Generated summary (final status: rejected).',
      ],
      summary: `## Workflow Summary\n**Task:** ${task}\n**Status:** \`rejected\` | **Approval:** \`rejected\`\n\nNo files were modified and tests were skipped safely.`,
    })
  }

  if (action === 'approve') {
    return res.status(200).json({
      task,
      status: 'completed',
      approval_status: 'approved',
      attempt: 2,
      files_changed: ['calculator.py'],
      test_results: { passed: true, returncode: 0, duration_s: 0.34 },
      messages: [
        '[Planner] Gathered 3 context item(s) via Codebase MCP.',
        '[Approval] Edits approved by human checkpoint.',
        '[Coder] Attempt 1: fixed add() via codebase_write_file (zero-division guard omitted).',
        '[Tester] Attempt 1: unittest FAILED — AssertionError: ValueError not raised for divide(10, 0).',
        '[Conditional Edge] test_results.passed == False & attempt (1) < max_attempts (3) -> loop to Coder.',
        '[Coder] Attempt 2: added ValueError guard on b == 0 using test failure feedback.',
        '[Tester] Attempt 2: unittest PASSED (3/3 tests, exit=0, 0.34s).',
        '[Documenter] Generated grounded Markdown summary (final status: completed).',
      ],
      summary: `## Workflow Summary\n**Task:** ${task}\n**Status:** \`completed\` | **Approval:** \`approved\`\n\n### Files Changed\n- \`calculator.py\`\n\n### Test Results\n**PASSED** after **2** attempt(s) (3/3 tests green, exit code \`0\`, 0.34s).`,
    })
  }

  return res.status(400).json({ error: `Unknown workflow action: ${action}` })
}
