import { FormEvent, useEffect, useState } from "react";
import { api } from "../api";
import { Field } from "../components";
import type { Team } from "../types";

export function AdminPage() {
  const [tab, setTab] = useState<"bereal" | "announce" | "teams" | "audit">("bereal");
  return (
    <div className="stack">
      <div className="tabs" style={{ gridTemplateColumns: "repeat(4, 1fr)" }}>
        <button className={`tab ${tab === "bereal" ? "active" : ""}`} onClick={() => setTab("bereal")}>
          Бирил
        </button>
        <button className={`tab ${tab === "announce" ? "active" : ""}`} onClick={() => setTab("announce")}>
          Эфир
        </button>
        <button className={`tab ${tab === "teams" ? "active" : ""}`} onClick={() => setTab("teams")}>
          Команды
        </button>
        <button className={`tab ${tab === "audit" ? "active" : ""}`} onClick={() => setTab("audit")}>
          Журнал
        </button>
      </div>
      {tab === "bereal" ? <BerealAdmin /> : null}
      {tab === "announce" ? <AnnounceAdmin /> : null}
      {tab === "teams" ? <TeamsAdmin /> : null}
      {tab === "audit" ? <AuditAdmin /> : null}
    </div>
  );
}

function BerealAdmin() {
  const [condition, setCondition] = useState("");
  const [duration, setDuration] = useState(300);
  const [file, setFile] = useState<File | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    if (!file) {
      setError("Нужно эталонное фото");
      return;
    }
    try {
      await api.startBereal(condition, duration, file);
      setMessage("Раунд бирила запущен");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось запустить");
    }
  };

  return (
    <form className="card stack" onSubmit={(event) => void submit(event)}>
      <h2>Новый бирил</h2>
      <Field label="Условие">
        <textarea value={condition} onChange={(event) => setCondition(event.target.value)} />
      </Field>
      <Field label="Длительность, сек">
        <input
          type="number"
          min={30}
          max={3600}
          value={duration}
          onChange={(event) => setDuration(Number(event.target.value))}
        />
      </Field>
      <input type="file" accept="image/jpeg,image/png,image/webp" onChange={(event) => setFile(event.target.files?.[0] ?? null)} />
      {error ? <div className="error">{error}</div> : null}
      {message ? <div className="success">{message}</div> : null}
      <button className="btn btn-primary btn-block">Запустить раунд</button>
    </form>
  );
}

function AnnounceAdmin() {
  const [text, setText] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    await api.announce(text);
    setText("");
    setMessage("Объявление отправлено");
  };
  return (
    <form className="card stack" onSubmit={(event) => void submit(event)}>
      <h2>Объявление командам</h2>
      <textarea value={text} onChange={(event) => setText(event.target.value)} />
      {message ? <div className="success">{message}</div> : null}
      <button className="btn btn-primary btn-block">Отправить</button>
    </form>
  );
}

function TeamsAdmin() {
  const [items, setItems] = useState<Team[]>([]);
  const [title, setTitle] = useState("");
  const [login, setLogin] = useState("");
  const [password, setPassword] = useState("");
  const [isAdmin, setIsAdmin] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = () => {
    api.teams().then((data) => setItems(data.items));
  };

  useEffect(() => {
    load();
  }, []);

  const create = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    try {
      await api.createTeam({ title, login, password, is_admin: isAdmin });
      setTitle("");
      setLogin("");
      setPassword("");
      load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось создать");
    }
  };

  return (
    <div className="stack">
      <form className="card stack" onSubmit={(event) => void create(event)}>
        <h2>Новая команда или админ</h2>
        <input placeholder="Название" value={title} onChange={(event) => setTitle(event.target.value)} />
        <input placeholder="Логин" value={login} onChange={(event) => setLogin(event.target.value)} />
        <input placeholder="Пароль" value={password} onChange={(event) => setPassword(event.target.value)} />
        <label className="muted">
          <input type="checkbox" checked={isAdmin} onChange={(event) => setIsAdmin(event.target.checked)} /> Администратор
        </label>
        {error ? <div className="error">{error}</div> : null}
        <button className="btn btn-primary">Создать</button>
      </form>
      {items.map((team) => (
        <div className="card stack" key={team.id}>
          <strong>
            {team.title} · {team.login} {team.is_admin ? "· админ" : ""}
          </strong>
          <div className="muted">{team.is_active ? "активна" : "выключена"}</div>
          <div className="row">
            <button
              className="btn btn-ghost"
              onClick={() => void api.updateTeam(team.id, { is_active: !team.is_active }).then(load)}
            >
              {team.is_active ? "Выключить" : "Включить"}
            </button>
            <button
              className="btn btn-ghost"
              onClick={() => {
                const next = window.prompt("Новый пароль");
                if (next) void api.resetPassword(team.id, next);
              }}
            >
              Сбросить пароль
            </button>
          </div>
        </div>
      ))}
    </div>
  );
}

function AuditAdmin() {
  const [items, setItems] = useState<{ id: number; action: string; details: string; actor: string | null; created_at: string | null }[]>(
    [],
  );
  useEffect(() => {
    api.audit().then((data) => setItems(data.items));
  }, []);
  if (items.length === 0) return <div className="empty">Журнал пуст</div>;
  return (
    <div className="stack">
      {items.map((item) => (
        <div className="card" key={item.id}>
          <strong>{item.actor || "система"}</strong>
          <div>
            {item.action}: {item.details}
          </div>
          <div className="muted">{item.created_at}</div>
        </div>
      ))}
    </div>
  );
}
