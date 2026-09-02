import { useEffect, useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import type { ReviewItem } from "../types";

export function ReviewsPage() {
  const { me, refresh } = useAuth();
  const [items, setItems] = useState<ReviewItem[]>([]);
  const [teamId, setTeamId] = useState("");
  const [kind, setKind] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);

  const load = () => {
    api
      .reviews(teamId, kind)
      .then((data) => setItems(data.items))
      .catch((err: Error) => setError(err.message));
  };

  useEffect(() => {
    load();
  }, [me, teamId, kind]);

  const decide = async (id: number, action: "approve" | "reject") => {
    setBusyId(id);
    setError(null);
    try {
      const result = (await (action === "approve" ? api.approve(id) : api.reject(id))) as {
        already_reviewed?: boolean;
        reviewed_by?: string;
        verdict?: string;
        won?: boolean;
      };
      if (result.already_reviewed) {
        setItems((current) =>
          current.map((item) =>
            item.id === id
              ? { ...item, reviewed_by: result.reviewed_by, verdict: result.verdict }
              : item,
          ),
        );
      } else {
        setItems((current) => current.filter((item) => item.id !== id));
      }
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось проверить");
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="stack">
      <div className="row">
        <input
          placeholder="ID команды"
          value={teamId}
          onChange={(event) => setTeamId(event.target.value)}
        />
        <select value={kind} onChange={(event) => setKind(event.target.value)}>
          <option value="">Все типы</option>
          <option value="standart">Обычные</option>
          <option value="contributor">Партнёры</option>
          <option value="graffiti">Тренажёры</option>
          <option value="bereal">Бирил</option>
        </select>
      </div>
      {error ? <div className="error">{error}</div> : null}
      {items.length === 0 ? <div className="empty">Непроверенных ответов нет</div> : null}
      {items.map((item) => (
        <article className="card stack" key={item.id}>
          <h2>
            {item.team_title} · {item.kind_label} №{item.puzzle_number}
          </h2>
          {item.is_hint ? <p className="muted">Команда брала подсказку</p> : null}
          <img className="photo" src={item.photo_url} alt="Ответ команды" />
          {item.answer_text ? <p>Ответ команды: {item.answer_text}</p> : null}
          {item.puzzle_text ? <p className="muted">Загадка: {item.puzzle_text}</p> : null}
          {item.correct_answer ? <p>Правильный ответ: {item.correct_answer}</p> : null}
          {item.reference_photo_url ? (
            <img className="photo" src={item.reference_photo_url} alt="Эталон" />
          ) : null}
          {item.bereal_reference_url ? (
            <img className="photo" src={item.bereal_reference_url} alt="Эталон бирила" />
          ) : null}
          {item.reviewed_by ? (
            <div className="banner">
              Уже проверил {item.reviewed_by}: {item.verdict === "accepted" ? "принято" : "отклонено"}
            </div>
          ) : (
            <div className="row">
              <button
                className="btn btn-success"
                disabled={busyId === item.id}
                onClick={() => void decide(item.id, "approve")}
              >
                Принять
              </button>
              <button
                className="btn btn-danger"
                disabled={busyId === item.id}
                onClick={() => void decide(item.id, "reject")}
              >
                Отклонить
              </button>
            </div>
          )}
        </article>
      ))}
    </div>
  );
}
