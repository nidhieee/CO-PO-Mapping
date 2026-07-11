import { Card } from "@/components/shared/Card";

export function WorkspaceTablesSection() {
  return (
    <div className="mt-8 space-y-6">
      
      {/* CO Summary Table */}
      <Card className="overflow-hidden">
        <div className="px-6 py-5 border-b border-border/40 bg-gray-50/50">
          <h3 className="text-lg font-semibold text-foreground">CO Summary</h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="text-xs text-muted-foreground uppercase bg-gray-50/30">
              <tr>
                <th className="px-6 py-4 font-medium">CO</th>
                <th className="px-6 py-4 font-medium">Questions</th>
                <th className="px-6 py-4 font-medium">Average</th>
                <th className="px-6 py-4 font-medium">Attainment</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border/40">
              {[1, 2, 3, 4, 5].map((co) => (
                <tr key={co} className="hover:bg-gray-50/50 transition-colors">
                  <td className="px-6 py-4 font-medium text-foreground">CO{co}</td>
                  <td className="px-6 py-4 text-muted-foreground">Q{co}, Q{co + 5}</td>
                  <td className="px-6 py-4 text-muted-foreground">{(65 + co * 3).toFixed(1)}</td>
                  <td className="px-6 py-4">
                    <span className="inline-flex items-center rounded-full bg-green-50 px-2.5 py-0.5 text-xs font-semibold text-green-700">
                      {70 + co * 2}%
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      {/* Question Summary Table */}
      <Card className="overflow-hidden">
        <div className="px-6 py-5 border-b border-border/40 bg-gray-50/50">
          <h3 className="text-lg font-semibold text-foreground">Question Summary</h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="text-xs text-muted-foreground uppercase bg-gray-50/30">
              <tr>
                <th className="px-6 py-4 font-medium">Question</th>
                <th className="px-6 py-4 font-medium">Mapped CO</th>
                <th className="px-6 py-4 font-medium">Average Marks</th>
                <th className="px-6 py-4 font-medium">Attainment</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border/40">
              {[1, 2, 3, 4, 5].map((q) => (
                <tr key={q} className="hover:bg-gray-50/50 transition-colors">
                  <td className="px-6 py-4 font-medium text-foreground">Q{q}</td>
                  <td className="px-6 py-4 text-muted-foreground">CO{q}</td>
                  <td className="px-6 py-4 text-muted-foreground">{(4.2 + (q % 2)).toFixed(1)} / 5</td>
                  <td className="px-6 py-4">
                    <span className="inline-flex items-center rounded-full bg-green-50 px-2.5 py-0.5 text-xs font-semibold text-green-700">
                      {80 + q}%
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
      
    </div>
  );
}
