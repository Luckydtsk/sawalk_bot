import { useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { StatusBadge, SubmitForm } from "../components";
import type { PuzzleCard, PuzzleKind } from "../types";

const TABS: { id: PuzzleKind; label: string }[] = [
  { id: "standart", label: "Обычные" },
  { id: "contributor", label: "Партнёры" },
  { id: "graffiti", label: "Тренажёры" },
];

export function HomePage() {
  const { me, refresh } = useAuth();
  const [tab, setTab] = useState<PuzzleKind>("standart");
  const [selected, setSelected] = useState<PuzzleCard | null>(null);
  const [hint, setHint] = useState<{ text: string; photo_count: number } | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  if (!me || me.team.is_admin) return null;
  const cards = me.puzzles?.[tab] ?? [];

  const close = () => {
    setSelected(null);
    setHint(null);
    setMessage(null);
    setError(null);
  };

  return (
    <div className="stack">
      <div className="tabs">
        {TABS.map((item) => (
          <button
            key={item.id}
            className={`tab ${tab === item.id ? "active" : ""}`}
            onClick={() => setTab(item.id)}
          >
            {item.label}
          </button>
        ))}
      </div>
      {cards.length === 0 ? (
        <div className="empty">Заданий пока нет</div>
      ) : (
        <div className="puzzle-grid">
          {cards.map((card) => (
            <button key={`${card.kind}-${card.number}`} className="puzzle-card" onClick={() => setSelected(card)}>
              <span>№ {card.number}</span>
              <StatusBadge status={card.status} />
            </button>
          ))}
        </div>
      )}

      {selected ? (
        <div className="modal-backdrop" onClick={close}>
          <div className="modal stack" onClick={(event) => event.stopPropagation()}>
            <h2>
              {selected.kind_label} № {selected.number}
            </h2>
            <StatusBadge status={selected.status} />
            {selected.has_hint ? <p className="muted">Подсказка получена: за правильный ответ будет половина баллов</p> : null}
            {message ? <div className="success">{message}</div> : null}
            {error ? <div className="error">{error}</div> : null}
            {hint ? (
              <div className="card stack">
                {hint.text ? <p>{hint.text}</p> : <p className="muted">Подсказка в фотографиях</p>}
                {Array.from({ length: hint.photo_count }).map((_, index) => (
                  <img
                    key={index}
                    className="photo"
                    src={`/api/media/hint/${selected.kind}/${selected.number}/${index}`}
                    alt="Подсказка"
                  />
                ))}
              </div>
            ) : null}
            <div className="row">
              {selected.hint_available && selected.can_submit ? (
                <button
                  className="btn btn-ghost"
                  onClick={() => {
                    void api
                      .takeHint(selected.kind, selected.number)
                      .then(setHint)
                      .catch((err: Error) => setError(err.message));
                  }}
                >
                  Получить подсказку
                </button>
              ) : null}
            </div>
            {selected.can_submit ? (
              <SubmitForm
                pending={pending}
                needText={selected.kind !== "graffiti"}
                onSubmit={async (photo, text) => {
                  setPending(true);
                  try {
                    const result = await api.submitAnswer(selected.kind, selected.number, photo, text);
                    setMessage(result.message);
                    setSelected({ ...selected, status: "pending", can_submit: false });
                    await refresh();
                  } finally {
                    setPending(false);
                  }
                }}
              />
            ) : (
              <p className="muted">
                {selected.status === "pending"
                  ? "Ответ уже отправлен и ждёт проверки"
                  : "Эта загадка уже сдана"}
              </p>
            )}
            <button className="btn btn-ghost btn-block" onClick={close}>
              Закрыть
            </button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
