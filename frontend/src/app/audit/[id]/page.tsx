'use client'

import { useState, useEffect } from 'react'
import { getJob, submitCorrection } from '@/lib/api'
import { useParams } from 'next/navigation'

export default function AuditPage() {
  const params = useParams()
  const jobId = params.id as string
  const [job, setJob] = useState<any>(null)
  const [correctionForm, setCorrectionForm] = useState({
    polygon_id: '',
    correction_type: 'topology',
    original_value: '',
    corrected_value: '',
    notes: '',
  })
  const [submitted, setSubmitted] = useState(false)

  useEffect(() => {
    if (!jobId) return
    const poll = async () => {
      const data = await getJob(jobId)
      setJob(data)
      if (data.status !== 'complete' && data.status !== 'error') {
        setTimeout(poll, 2000)
      }
    }
    poll()
  }, [jobId])

  const handleCorrection = async () => {
    await submitCorrection({
      job_id: jobId,
      ...correctionForm,
    })
    setSubmitted(true)
    setTimeout(() => setSubmitted(false), 3000)
  }

  if (!job) {
    return (
      <div className="min-h-screen bg-[#0a0a1a] flex items-center justify-center">
        <div className="w-6 h-6 border-2 border-[#7c6af7] border-t-transparent rounded-full animate-spin" />
      </div>
    )
  }

  const report = job.trust_report

  if (!report) {
    return (
      <div className="min-h-screen bg-[#0a0a1a] p-8">
        <div className="max-w-4xl mx-auto">
          <h1 className="text-xl font-bold text-white mb-4">Job {jobId}</h1>
          <p className="text-gray-400">Status: {job.status} ({job.progress}%)</p>
          {job.status === 'processing' && (
            <div className="mt-4 w-full bg-gray-800 rounded-full h-2">
              <div
                className="bg-[#7c6af7] h-2 rounded-full transition-all duration-500"
                style={{ width: `${job.progress}%` }}
              />
            </div>
          )}
        </div>
      </div>
    )
  }

  const scoreColor = report.trust_score >= 80 ? 'text-emerald-400'
    : report.trust_score >= 60 ? 'text-amber-400' : 'text-red-400'

  const routeConfig: Record<string, { color: string; label: string }> = {
    auto_approve: { color: 'bg-emerald-500/20 text-emerald-400 border-emerald-500/30', label: 'AUTO-APPROVE' },
    quick_review: { color: 'bg-amber-500/20 text-amber-400 border-amber-500/30', label: 'QUICK REVIEW' },
    full_qa: { color: 'bg-red-500/20 text-red-400 border-red-500/30', label: 'FULL QA' },
  }
  const rc = routeConfig[report.qa_route] || routeConfig.full_qa

  return (
    <div className="min-h-screen bg-[#0a0a1a] p-8">
      <div className="max-w-6xl mx-auto space-y-8">
        {/* Back link */}
        <a href="/" className="text-[#7c6af7] text-sm hover:underline">&larr; Back to Dashboard</a>

        {/* Header */}
        <div className="flex items-start justify-between">
          <div>
            <h1 className="text-2xl font-bold text-white">{report.filename}</h1>
            <p className="text-gray-500 text-sm mt-1">Job {jobId}</p>
          </div>
          <div className="text-right">
            <div className={`text-7xl font-black ${scoreColor}`}>{report.trust_score}</div>
            <span className={`px-3 py-1 rounded text-xs font-bold border ${rc.color} inline-block mt-2`}>
              {rc.label}
            </span>
          </div>
        </div>

        {/* Summary */}
        <div className="p-6 rounded-xl border border-gray-800 bg-gray-900/50">
          <p className="text-gray-300 leading-relaxed">{report.plain_english_summary}</p>
          <div className="flex gap-8 mt-4 text-sm">
            <span><strong className="text-red-400">{report.critical_issues}</strong> <span className="text-gray-500">critical</span></span>
            <span><strong className="text-amber-400">{report.warning_issues}</strong> <span className="text-gray-500">warnings</span></span>
            <span><strong className="text-white">{report.total_issues}</strong> <span className="text-gray-500">total</span></span>
            <span><strong className="text-[#7c6af7]">{report.estimated_savings_minutes}</strong> <span className="text-gray-500">min saved</span></span>
          </div>
        </div>

        {/* Agent Breakdown */}
        <div>
          <h2 className="text-sm font-semibold text-gray-400 uppercase tracking-wider mb-3">Agent Results</h2>
          <div className="grid grid-cols-3 gap-4">
            {report.agent_results?.map((a: any) => (
              <div key={a.agent_name} className="p-4 rounded-xl border border-gray-800 bg-gray-900/50">
                <p className="font-semibold text-[#7c6af7] text-sm">{a.agent_name}</p>
                <div className="flex justify-between mt-2 text-xs text-gray-400">
                  <span>{a.issues.length} issues</span>
                  <span>{a.processing_time_ms}ms</span>
                </div>
                {a.issues.length > 0 && (
                  <div className="mt-2 space-y-1">
                    {a.issues.slice(0, 3).map((issue: any) => (
                      <p key={issue.issue_id} className="text-xs text-gray-500 truncate">
                        <span className={
                          issue.severity === 'critical' ? 'text-red-400' :
                          issue.severity === 'warning' ? 'text-amber-400' : 'text-blue-400'
                        }>[{issue.severity}]</span>{' '}
                        {issue.description}
                      </p>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>

        {/* All Issues */}
        <div>
          <h2 className="text-sm font-semibold text-gray-400 uppercase tracking-wider mb-3">All Issues</h2>
          <div className="rounded-xl border border-gray-800 overflow-hidden">
            <table className="w-full text-sm">
              <thead>
                <tr className="bg-gray-900/80 text-gray-400 text-xs uppercase">
                  <th className="text-left px-4 py-2">Severity</th>
                  <th className="text-left px-4 py-2">Type</th>
                  <th className="text-left px-4 py-2">Description</th>
                  <th className="text-left px-4 py-2">Fix</th>
                </tr>
              </thead>
              <tbody>
                {report.geometry_issues?.map((issue: any) => (
                  <tr key={issue.issue_id} className="border-t border-gray-800/50">
                    <td className="px-4 py-2">
                      <span className={`px-1.5 py-0.5 rounded text-[10px] uppercase font-bold ${
                        issue.severity === 'critical' ? 'bg-red-500/20 text-red-400' :
                        issue.severity === 'warning' ? 'bg-amber-500/20 text-amber-400' :
                        'bg-blue-500/20 text-blue-400'
                      }`}>{issue.severity}</span>
                    </td>
                    <td className="px-4 py-2 text-gray-500 text-xs uppercase">{issue.type}</td>
                    <td className="px-4 py-2 text-gray-300 text-xs">{issue.description}</td>
                    <td className="px-4 py-2 text-[#7c6af7]/60 text-xs">{issue.fix_suggestion}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* Correction Form */}
        <div className="p-6 rounded-xl border border-gray-800 bg-gray-900/50">
          <h2 className="text-sm font-semibold text-gray-400 uppercase tracking-wider mb-4">Submit Correction</h2>
          <div className="grid grid-cols-2 gap-4">
            <input
              className="bg-[#0a0a1a] border border-gray-800 rounded-lg px-3 py-2 text-sm text-white placeholder-gray-600"
              placeholder="Polygon ID"
              value={correctionForm.polygon_id}
              onChange={e => setCorrectionForm(f => ({ ...f, polygon_id: e.target.value }))}
            />
            <select
              className="bg-[#0a0a1a] border border-gray-800 rounded-lg px-3 py-2 text-sm text-white"
              value={correctionForm.correction_type}
              onChange={e => setCorrectionForm(f => ({ ...f, correction_type: e.target.value }))}
            >
              <option value="scale">Scale Error</option>
              <option value="topology">Topology Error</option>
              <option value="class_mismatch">Class Mismatch</option>
              <option value="missing_object">Missing Object</option>
              <option value="duplicate_region">Duplicate Region</option>
              <option value="sliver">Sliver Artifact</option>
            </select>
            <input
              className="bg-[#0a0a1a] border border-gray-800 rounded-lg px-3 py-2 text-sm text-white placeholder-gray-600"
              placeholder="Original value"
              value={correctionForm.original_value}
              onChange={e => setCorrectionForm(f => ({ ...f, original_value: e.target.value }))}
            />
            <input
              className="bg-[#0a0a1a] border border-gray-800 rounded-lg px-3 py-2 text-sm text-white placeholder-gray-600"
              placeholder="Corrected value"
              value={correctionForm.corrected_value}
              onChange={e => setCorrectionForm(f => ({ ...f, corrected_value: e.target.value }))}
            />
            <textarea
              className="col-span-2 bg-[#0a0a1a] border border-gray-800 rounded-lg px-3 py-2 text-sm text-white placeholder-gray-600"
              placeholder="Notes (optional)"
              rows={2}
              value={correctionForm.notes}
              onChange={e => setCorrectionForm(f => ({ ...f, notes: e.target.value }))}
            />
          </div>
          <button
            onClick={handleCorrection}
            className="mt-4 px-6 py-2 bg-[#7c6af7] text-white text-sm font-semibold rounded-lg hover:bg-[#6b5ce6] transition-colors"
          >
            Submit Correction
          </button>
          {submitted && (
            <span className="ml-3 text-emerald-400 text-sm">Correction recorded for active learning</span>
          )}
        </div>
      </div>
    </div>
  )
}
