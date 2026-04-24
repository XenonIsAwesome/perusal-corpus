import { useState } from "react";
import { describe, fetchParcel } from "./api";

export function App({ base }: { base: string }) {
  const [id, setId] = useState("");
  const [answer, setAnswer] = useState("");

  async function look() {
    const parcel = await fetchParcel(base, id);
    setAnswer(describe(parcel));
  }

  return (
    <main>
      <h1>Where is my parcel?</h1>
      <input value={id} onChange={(e) => setId(e.target.value)} />
      <button onClick={look}>Track</button>
      <p>{answer}</p>
      <footer>Lanternfish</footer>
    </main>
  );
}
