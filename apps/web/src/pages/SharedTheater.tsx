import { useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import { TheaterView } from "./Theater";

export function SharedTheater() {
  const { token = "" } = useParams();
  const q = useQuery({
    queryKey: ["share", token],
    queryFn: () => api.shared(token),
  });
  if (q.isError)
    return <p className="p-8 text-red">{(q.error as Error).message}</p>;
  if (!q.data?.rehearsal)
    return <p className="p-8 text-ink-3">Setting the stage</p>;
  return (
    <TheaterView
      r={q.data.rehearsal}
      title={q.data.plan.doc?.title ?? q.data.plan.title}
      planId={q.data.plan.id}
      backTo={`/s/${token}`}
      doc={q.data.plan.doc}
    />
  );
}
