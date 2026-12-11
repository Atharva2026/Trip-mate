import { useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import { TheaterView } from "./Theater";
import { LoadFailed, PageLoading } from "./NotFound";

export function SharedTheater() {
  const { token = "" } = useParams();
  const q = useQuery({
    queryKey: ["share", token],
    queryFn: () => api.shared(token),
  });
  if (q.isError) return <LoadFailed error={q.error} what="shared trip" />;
  if (!q.data?.rehearsal) return <PageLoading label="Setting the stage" />;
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
