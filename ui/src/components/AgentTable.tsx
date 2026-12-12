import type { AgentStat } from "../api";
import { agentColor, fmtInt, fmtSecs } from "../format";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/shadcn/table";

export function AgentTable({ agents }: { agents: AgentStat[] }) {
  if (!agents.length) return <p className="text-sm text-dim">No agent has run yet.</p>;
  return (
    <Table>
        <TableHeader>
          <TableRow className="border-line hover:bg-transparent">
            <TableHead className="pr-4 text-xs text-dim">Agent</TableHead>
            <TableHead className="pr-4 text-right text-xs text-dim">Calls</TableHead>
            <TableHead className="pr-4 text-right text-xs text-dim">Tool calls</TableHead>
            <TableHead className="pr-4 text-right text-xs text-dim">Tokens in</TableHead>
            <TableHead className="pr-4 text-right text-xs text-dim">Tokens out</TableHead>
            <TableHead className="pr-4 text-right text-xs text-dim">Time</TableHead>
            <TableHead className="text-right text-xs text-dim">Failed</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody className="num">
          {agents.map((a) => (
            <TableRow key={a.agent} className="border-line/60 hover:bg-panel-2/70">
              <TableCell className="pr-4 font-sans font-medium" style={{ color: agentColor(a.agent) }}>
                <span className="mr-2 inline-block h-2.5 w-2.5 rounded-full align-middle" style={{ background: agentColor(a.agent) }} aria-hidden />
                {a.agent}
              </TableCell>
              <TableCell className="pr-4 text-right">{a.calls}</TableCell>
              <TableCell className="pr-4 text-right">{fmtInt(a.tool_calls)}</TableCell>
              <TableCell className="pr-4 text-right">{fmtInt(a.tokens_in)}</TableCell>
              <TableCell className="pr-4 text-right">{fmtInt(a.tokens_out)}</TableCell>
              <TableCell className="pr-4 text-right">{fmtSecs(a.seconds)}</TableCell>
              <TableCell className={a.failed ? "text-right text-bad" : "text-right text-dim"}>
                {a.failed ? `✕ ${a.failed}` : "0"}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
  );
}
