import { useEffect, useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import type { LeaderboardCell, LeaderboardRow } from "../types";

function cellView(cells: LeaderboardCell[] | undefined) {
  if (!cells || cells.length === 0) return { points: 0, details: "—" };
  const points = cells.reduce((sum, cell) => sum + (cell.points || 0), 0);
  const details = cells
    .map((cell) => {
      if (cell.status === "approved" && cell.points != null) {
        return `#${cell.puzzle_number}:${cell.points}${cell.with_hint ? "½" : ""}`;
      }
      if (cell.status === "pending") return `#${cell.puzzle_number}:⏳`;
      if (cell.status === "rejected") return `#${cell.puzzle_number}:✕`;
      return `#${cell.puzzle_number}`;
    })
    .join(" ");
  return { points, details };
}

export function LeaderboardPage() {
  const { me } = useAuth();
  const [rows, setRows] = useState<LeaderboardRow[]>([]);
  const [error, setError] = useState<string | null>(null);
  const isAdmin = Boolean(me?.team.is_admin);

  useEffect(() => {
    api
      .leaderboard()
      .then((data) => setRows(data.items))
      .catch((err: Error) => setError(err.message));
  }, [me]);

  if (error) return <div className="error">{error}</div>;
  if (rows.length === 0) return <div className="empty">Таблица пока пустая</div>;

  return (
    <div className="card">
      <div className="topbar">
        <h2>Результаты</h2>
        {isAdmin ? (
          <a className="btn btn-ghost" href="/api/admin/leaderboard.csv">
            CSV
          </a>
        ) : null}
      </div>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>#</th>
              <th>Команда</th>
              {isAdmin ? (
                <>
                  <th>Обычные</th>
                  <th>Партнёры</th>
                  <th>Тренажёры</th>
                  <th>Бирилы</th>
                </>
              ) : null}
              <th>Сумма</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => {
              const standart = cellView(row.standart);
              const contributor = cellView(row.contributor);
              const graffiti = cellView(row.graffiti);
              const bereal = cellView(row.bereal);
              return (
                <tr key={row.team_id} style={row.team_id === me?.team.id ? { background: "#1a3348" } : undefined}>
                  <td>{row.place}</td>
                  <td>{row.title}</td>
                  {isAdmin ? (
                    <>
                      <td>
                        {standart.points}
                        <div className="muted">{standart.details}</div>
                      </td>
                      <td>
                        {contributor.points}
                        <div className="muted">{contributor.details}</div>
                      </td>
                      <td>
                        {graffiti.points}
                        <div className="muted">{graffiti.details}</div>
                      </td>
                      <td>
                        {bereal.points}
                        <div className="muted">{bereal.details}</div>
                      </td>
                    </>
                  ) : null}
                  <td className="cell-approved">{row.total}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
