import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/api/client";
import { useSettings } from "./use-settings";

export function useRepositories() {
  const { settings } = useSettings();
  return useQuery({
    queryKey: ["repositories", settings.workspaceId],
    queryFn: () => api.listRepositories(settings.workspaceId),
    refetchInterval: 30_000,
  });
}

export function useIngestRepository() {
  const qc = useQueryClient();
  const { settings } = useSettings();
  return useMutation({
    mutationFn: (body: { source_type: "github" | "local"; source: string; name?: string }) =>
      api.ingestRepository({ ...body, workspace_id: settings.workspaceId }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["repositories"] });
    },
  });
}

export function useRefreshRepository() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (repoId: string) => api.refreshRepository(repoId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["repositories"] });
      qc.invalidateQueries({ queryKey: ["repo-files"] });
      qc.invalidateQueries({ queryKey: ["repo-file-content"] });
      qc.invalidateQueries({ queryKey: ["repo-dependencies"] });
    },
  });
}

export function useDeleteRepository() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (repoId: string) => api.deleteRepository(repoId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["repositories"] });
    },
  });
}

export function useRepositoryFiles(repoId: string | null) {
  return useQuery({
    queryKey: ["repo-files", repoId],
    queryFn: () => api.listRepositoryFiles(repoId!),
    enabled: !!repoId,
  });
}

export function useRepositoryFileContent(repoId: string | null, filePath: string | null) {
  return useQuery({
    queryKey: ["repo-file-content", repoId, filePath],
    queryFn: () => api.getRepositoryFile(repoId!, filePath!),
    enabled: !!repoId && !!filePath,
  });
}

export function useRepositoryDependencies(repoId: string | null, filePath?: string | null) {
  return useQuery({
    queryKey: ["repo-dependencies", repoId, filePath ?? null],
    queryFn: () => api.getRepositoryDependencies(repoId!, filePath ?? undefined),
    enabled: !!repoId,
  });
}
