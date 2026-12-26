import type { RouteObject } from "react-router";

import { InsightsPage } from "../features/analytics/InsightsPage";
import { LoginPage } from "../features/auth/LoginPage";
import { FoodFindsPage } from "../features/capture/FoodFindsPage";
import { LeftoverPage } from "../features/capture/LeftoverPage";
import { DashboardPage } from "../features/dashboard/DashboardPage";
import { AddStockPage } from "../features/inventory/AddStockPage";
import { InventoryPage } from "../features/inventory/InventoryPage";
import { ProductPage } from "../features/inventory/ProductPage";
import { FlavorMapPage } from "../features/flavorMap/FlavorMapPage";
import { RecipeEditPage } from "../features/recipes/RecipeEditPage";
import { RecipePage } from "../features/recipes/RecipePage";
import { RecipesPage } from "../features/recipes/RecipesPage";
import { StarterPage } from "../features/recipes/StarterPage";
import { ScanPage } from "../features/scanner/ScanPage";
import { SettingsPage } from "../features/settings/SettingsPage";
import { CheckoutPage } from "../features/shopping/CheckoutPage";
import { ShoppingPage } from "../features/shopping/ShoppingPage";
import { TripPage } from "../features/trips/TripPage";
import { TripsPage } from "../features/trips/TripsPage";
import { NotFoundPage } from "./NotFoundPage";
import { RouteError } from "./RouteError";
import { ShellLayout } from "./ShellLayout";

export const routes: RouteObject[] = [
  { path: "/login", element: <LoginPage />, errorElement: <RouteError /> },
  {
    element: <ShellLayout />,
    errorElement: <RouteError />,
    children: [
      { index: true, element: <DashboardPage /> },
      { path: "inventory", element: <InventoryPage /> },
      { path: "inventory/new", element: <AddStockPage /> },
      { path: "inventory/scan", element: <ScanPage /> },
      { path: "leftovers/new", element: <LeftoverPage /> },
      { path: "food-finds", element: <FoodFindsPage /> },
      { path: "inventory/products/:productId", element: <ProductPage /> },
      { path: "shopping", element: <ShoppingPage /> },
      { path: "shopping/checkout", element: <CheckoutPage /> },
      { path: "shopping/trips", element: <TripsPage /> },
      { path: "shopping/trips/:tripId", element: <TripPage /> },
      { path: "recipes", element: <RecipesPage /> },
      { path: "recipes/new", element: <RecipeEditPage /> },
      { path: "recipes/starters/:slug", element: <StarterPage /> },
      { path: "recipes/flavor-map", element: <FlavorMapPage /> },
      { path: "recipes/:recipeId", element: <RecipePage /> },
      { path: "recipes/:recipeId/edit", element: <RecipeEditPage /> },
      { path: "insights", element: <InsightsPage /> },
      { path: "settings", element: <SettingsPage /> },
      { path: "*", element: <NotFoundPage /> },
    ],
  },
];
