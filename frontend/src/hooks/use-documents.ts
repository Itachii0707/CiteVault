import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "@/api/client";
import { useSettings } from "./use-settings";

export function useDocuments() {
  const { settings } = useSettings();
  return useQuery({
    queryKey: ["documents", settings.workspaceId],
    queryFn: () => api.listDocuments(settings.workspaceId),
    refetchInterval: 30_000,
  });
}

export function useDocumentChunks(docId: string | null, full = false) {
  return useQuery({
    queryKey: ["documents", docId, "chunks", full],
    queryFn: () => api.getDocumentChunks(docId!, full),
    enabled: !!docId,
  });
}

export function useReindexDocument() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (docId: string) => api.reindexDocument(docId),
    onSuccess: (_data, docId) => {
      qc.invalidateQueries({ queryKey: ["documents"] });
      qc.invalidateQueries({ queryKey: ["documents", docId, "chunks"] });
    },
  });
}

export function useDeleteDocument() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (docId: string) => api.deleteDocument(docId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["documents"] });
    },
  });
}
