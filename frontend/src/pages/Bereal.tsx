import { useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { SubmitForm, formatTime, useCountdown } from "../components";

export function BerealPage() {
  const { me, refresh } = useAuth();
  const remaining = useCountdown(me?.bereal?.ends_at);
  const [message, setMessage] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  if (!me) return null;
  const round = me.bereal;
  if (!round || remaining <= 0) {
    return (
      <div className="card empty">
        Сейчас нет активного бирила. Следите за объявлением — раунд появится здесь сам.
      </div>
    );
  }

  return (
    <div className="stack">
      <div className="card stack">
        <h2>Бирил</h2>
        <div className="countdown">{formatTime(remaining)}</div>
        <p>{round.condition}</p>
        <img className="photo" src={`/api/media/bereal/${round.round_id}`} alt="Эталон бирила" />
      </div>
      {round.submitted ? (
        <div className="success">Фото за этот раунд уже отправлено</div>
      ) : (
        <div className="card">
          {message ? <div className="success">{message}</div> : null}
          <SubmitForm
            needText={false}
            pending={pending}
            onSubmit={async (photo) => {
              setPending(true);
              try {
                const result = await api.submitBereal(photo);
                setMessage(result.message);
                await refresh();
              } finally {
                setPending(false);
              }
            }}
          />
        </div>
      )}
    </div>
  );
}
