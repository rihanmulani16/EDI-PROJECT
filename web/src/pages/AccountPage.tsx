/** Full account profile page (drawer links land here). */
import { useQuery } from "@tanstack/react-query";
import { Link, useParams, useSearchParams } from "react-router-dom";
import AccountDrawer from "../components/AccountDrawer";
import { api } from "../lib/api";
import { useConsoleStore } from "../store/useConsoleStore";

export default function AccountPage() {
  const { accountId = "" } = useParams();
  const [params] = useSearchParams();
  const perspective = params.get("perspective_bank") ?? undefined;
  const { openDrawer } = useConsoleStore();

  const { data } = useQuery({
    queryKey: ["account", accountId, perspective],
    queryFn: () => api.account(accountId, perspective),
    enabled: !!accountId,
  });

  return (
    <div>
      <Link to="/" className="underline text-sm">
        ← Ring queue
      </Link>
      <h1 className="font-news text-2xl mt-2">Account profile</h1>
      {data && (
        <div className="mt-2 flex flex-wrap gap-2">
          {data.ring_ids.map((r) => (
            <Link key={r} to={`/rings/${r}`} className="chip underline">
              ring {r}
            </Link>
          ))}
        </div>
      )}
      <button className="btn mt-4" onClick={() => openDrawer(accountId)}>
        Open account drawer
      </button>
      <AccountDrawer />
    </div>
  );
}
