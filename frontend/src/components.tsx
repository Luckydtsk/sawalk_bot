import { FormEvent, ReactNode, useEffect, useState } from "react";
import { NavLink, Navigate, Outlet } from "react-router-dom";
import { useAuth } from "./auth";
import { useEvents } from "./useEvents";

const STATUS_LABEL = {
  none: "не сдана",
  pending: "на проверке",
  submitted: "сдана",
  approved: "принята",
  rejected: "отклонена",
};

export function statusLabel(status: keyof typeof STATUS_LABEL) {
  return STATUS_LABEL[status];
}

export function Layout() {
  const { me, loading, logout } = useAuth();
  useEvents(Boolean(me));

  if (loading) {
    return <div className="loading">Загрузка…</div>;
  }
  if (!me) {
    return <Navigate to="/login" replace />;
  }

  const admin = me.team.is_admin;
  return (
    <div className="app-shell">
      <header className="topbar">
        <div>
          <div className="brand">САВОК</div>
          <div className="muted">{me.team.title}</div>
        </div>
        <button className="btn btn-ghost" onClick={() => void logout()}>
          Выйти
        </button>
      </header>
      {me.announcement ? <div className="banner">{me.announcement.text}</div> : null}
      <Outlet />
      <nav className="nav">
        {admin ? (
          <>
            <NavLink to="/admin/reviews">Проверка</NavLink>
            <NavLink to="/admin">Орг</NavLink>
            <NavLink to="/leaderboard">Таблица</NavLink>
          </>
        ) : (
          <>
            <NavLink to="/" end>
              Задания
            </NavLink>
            <NavLink to="/bereal">Бирил</NavLink>
            <NavLink to="/leaderboard">Таблица</NavLink>
          </>
        )}
      </nav>
    </div>
  );
}

export function StatusBadge({ status }: { status: keyof typeof STATUS_LABEL }) {
  return <span className={`badge badge-${status}`}>{STATUS_LABEL[status]}</span>;
}

export function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="stack" style={{ gap: 6 }}>
      <span className="muted">{label}</span>
      {children}
    </label>
  );
}

export function useCountdown(endsAt: string | undefined) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [endsAt]);
  if (!endsAt) return 0;
  return Math.max(0, Math.floor((Date.parse(endsAt) - now) / 1000));
}

export function formatTime(total: number) {
  const minutes = Math.floor(total / 60);
  const seconds = total % 60;
  return `${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`;
}

export function SubmitForm({
  onSubmit,
  needText,
  pending,
}: {
  onSubmit: (photo: File, text?: string) => Promise<void>;
  needText: boolean;
  pending: boolean;
}) {
  const [text, setText] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [error, setError] = useState<string | null>(null);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    if (!file) {
      setError("Добавьте фотографию");
      return;
    }
    if (needText && !text.trim()) {
      setError("Напишите ответ");
      return;
    }
    try {
      await onSubmit(file, needText ? text.trim() : undefined);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ошибка отправки");
    }
  };

  return (
    <form className="stack" onSubmit={(event) => void submit(event)}>
      <input
        type="file"
        accept="image/jpeg,image/png,image/webp"
        onChange={(event) => setFile(event.target.files?.[0] ?? null)}
      />
      {needText ? (
        <textarea
          value={text}
          onChange={(event) => setText(event.target.value)}
          placeholder="Ваш ответ"
        />
      ) : (
        <p className="muted">Нужно только фото, без текста</p>
      )}
      {error ? <div className="error">{error}</div> : null}
      <button className="btn btn-primary btn-block" disabled={pending}>
        {pending ? "Отправляем…" : "Отправить ответ"}
      </button>
    </form>
  );
}
