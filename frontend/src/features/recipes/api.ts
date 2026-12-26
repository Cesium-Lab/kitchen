import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, type Schemas } from "../../api/client";
import { unwrap } from "../../api/errors";
import { refreshInventory } from "../inventory/api";
import { useIdempotentMutation } from "../inventory/useIdempotentMutation";

export type Recipe = Schemas["RecipeOut"];
export type RecipeSummary = Schemas["RecipeSummary"];
export type RecipeCreate = Schemas["RecipeCreate"];
export type RecipeUpdate = Schemas["RecipeUpdate"];
export type IngredientIn = Schemas["IngredientIn"];
export type Preview = Schemas["PreviewOut"];
export type IngredientPreview = Schemas["IngredientPreview"];
export type CookRequest = Schemas["CookRequest"];
export type CookResponse = Schemas["CookResponse"];
export type Suggestions = Schemas["RecipeSuggestions"];
export type SuggestedRecipe = Schemas["SuggestedRecipe"];
export type Starter = Schemas["StarterOut"];
export type StarterDetail = Schemas["StarterDetail"];
export type Availability = Schemas["Availability"];

/** Under the inventory prefix: stock changes change availability, and cooking changes
 * stock, so one invalidation keeps both fresh. */
const keys = {
  all: (hid: string) => ["households", hid, "inventory-data", "recipes"] as const,
  list: (hid: string, search: string) => [...keys.all(hid), "list", search] as const,
  recipe: (hid: string, id: string) => [...keys.all(hid), "recipe", id] as const,
  preview: (hid: string, id: string, body: unknown) =>
    [...keys.all(hid), "preview", id, body] as const,
  suggestions: (hid: string, mode: string, picked: string[]) =>
    [...keys.all(hid), "suggestions", mode, picked] as const,
  starter: (hid: string, slug: string) => [...keys.all(hid), "starter", slug] as const,
  cooks: (hid: string, recipeId: string) => [...keys.all(hid), "cooks", recipeId] as const,
};

export function useRecipes(hid: string, search: string) {
  return useQuery({
    queryKey: keys.list(hid, search),
    queryFn: async () =>
      unwrap(
        await api.GET("/api/v1/households/{household_id}/recipes", {
          params: { path: { household_id: hid }, query: search ? { search } : {} },
        }),
      ).items,
  });
}

export function useRecipe(hid: string, id: string | null) {
  return useQuery({
    queryKey: keys.recipe(hid, id ?? ""),
    enabled: Boolean(id),
    queryFn: async () =>
      unwrap(
        await api.GET("/api/v1/households/{household_id}/recipes/{recipe_id}", {
          params: { path: { household_id: hid, recipe_id: id ?? "" } },
        }),
      ),
  });
}

export function useSaveRecipe(hid: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, body }: { id: string | null; body: RecipeCreate | RecipeUpdate }) =>
      id
        ? unwrap(
            await api.PATCH("/api/v1/households/{household_id}/recipes/{recipe_id}", {
              params: { path: { household_id: hid, recipe_id: id } },
              body: body as RecipeUpdate,
            }),
          )
        : unwrap(
            await api.POST("/api/v1/households/{household_id}/recipes", {
              params: { path: { household_id: hid } },
              body: body as RecipeCreate,
            }),
          ),
    onSuccess: () => refreshInventory(client, hid),
  });
}

export function useArchiveRecipe(hid: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      unwrap(
        await api.DELETE("/api/v1/households/{household_id}/recipes/{recipe_id}", {
          params: { path: { household_id: hid, recipe_id: id } },
        }),
      );
    },
    onSuccess: () => refreshInventory(client, hid),
  });
}

export type PreviewBody = Schemas["PreviewRequest"];

export function usePreview(hid: string, id: string, body: PreviewBody, enabled: boolean) {
  return useQuery({
    queryKey: keys.preview(hid, id, body),
    enabled,
    queryFn: async () =>
      unwrap(
        await api.POST("/api/v1/households/{household_id}/recipes/{recipe_id}/preview", {
          params: { path: { household_id: hid, recipe_id: id } },
          body,
        }),
      ),
  });
}

export function useCook(hid: string, id: string) {
  const client = useQueryClient();
  return useIdempotentMutation(
    async (body: CookRequest, key: string) =>
      unwrap(
        await api.POST("/api/v1/households/{household_id}/recipes/{recipe_id}/cook", {
          params: {
            path: { household_id: hid, recipe_id: id },
            header: { "Idempotency-Key": key },
          },
          body,
        }),
      ),
    () => refreshInventory(client, hid),
  );
}

export function useCooks(hid: string, recipeId: string) {
  return useQuery({
    queryKey: keys.cooks(hid, recipeId),
    queryFn: async () =>
      unwrap(
        await api.GET("/api/v1/households/{household_id}/recipe-cooks", {
          params: { path: { household_id: hid }, query: { recipe_id: recipeId, limit: 5 } },
        }),
      ).items,
  });
}

export function useSuggestions(hid: string, mode: "make_now" | "use_up", picked: string[]) {
  return useQuery({
    queryKey: keys.suggestions(hid, mode, picked),
    enabled: mode === "make_now" || picked.length > 0,
    queryFn: async () =>
      unwrap(
        await api.GET("/api/v1/households/{household_id}/recipe-suggestions", {
          params: {
            path: { household_id: hid },
            query: { mode, ...(picked.length ? { product_ids: picked } : {}) },
          },
        }),
      ),
  });
}

export function useStarters(search: string) {
  return useQuery({
    queryKey: ["starter-recipes", search] as const,
    staleTime: Infinity, // bundled data
    queryFn: async () =>
      unwrap(
        await api.GET("/api/v1/starter-recipes", {
          params: { query: search ? { search } : {} },
        }),
      ).items,
  });
}

export function useStarter(hid: string, slug: string) {
  return useQuery({
    queryKey: keys.starter(hid, slug),
    queryFn: async () =>
      unwrap(
        await api.GET("/api/v1/households/{household_id}/starter-recipes/{slug}", {
          params: { path: { household_id: hid, slug } },
        }),
      ),
  });
}

export function useCopyStarter(hid: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async ({ slug, products }: { slug: string; products: (string | null)[] }) =>
      unwrap(
        await api.POST("/api/v1/households/{household_id}/starter-recipes/{slug}/copy", {
          params: { path: { household_id: hid, slug } },
          body: { products },
        }),
      ),
    onSuccess: () => refreshInventory(client, hid),
  });
}
