import { useQuery } from "@tanstack/react-query";
import { api } from "./api";

/** Photos and nearby places for a plan. Looked up once on the server; poll until ready. */
export function usePlaces(planId: string | undefined) {
  return useQuery({
    queryKey: ["places", planId],
    queryFn: () => api.places(planId!),
    enabled: Boolean(planId),
    staleTime: 5 * 60_000,
    refetchInterval: (q) =>
      q.state.data?.status === "pending" ||
      q.state.data?.status === "refreshing"
        ? 3000
        : false,
  });
}
