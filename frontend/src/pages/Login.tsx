import { FormEvent, useState } from "react";
import { Navigate } from "react-router-dom";
import { useAuth } from "../auth";
import { Field } from "../components";

export function LoginPage() {
  const { me, loading, login } = useAuth();
  const [loginValue, setLoginValue] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  if (!loading && me) {
    return <Navigate to={me.team.is_admin ? "/admin/reviews" : "/"} replace />;
  }

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setPending(true);
    setError(null);
    try {
      await login(loginValue, password);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось войти");
    } finally {
      setPending(false);
    }
  };

  return (
    <div className="app-shell login-hero">
      <div className="brand">САВОК</div>
      <p className="muted">Городской командный квест</p>
      <form className="card stack" onSubmit={(event) => void onSubmit(event)} style={{ marginTop: 24 }}>
        <h2>Вход команды</h2>
        <Field label="Логин">
          <input value={loginValue} onChange={(event) => setLoginValue(event.target.value)} autoComplete="username" />
        </Field>
        <Field label="Пароль">
          <input
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            autoComplete="current-password"
          />
        </Field>
        {error ? <div className="error">{error}</div> : null}
        <button className="btn btn-primary btn-block" disabled={pending}>
          {pending ? "Входим…" : "Войти"}
        </button>
      </form>
    </div>
  );
}
