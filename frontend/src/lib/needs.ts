// The access that each tab needs, for the screen that shows when a tab cannot be read.
// The reason of the failure comes from the back end. This list says what to ask for, and who can give it.

import type { SectionName } from "./types";

export interface Need {
  /** Who reads the data. */
  reads: string;
  /** What must be true, one item for each line. */
  needs: string[];
  /** Who can give the access. */
  who: string;
}

const APP_SP: Need = {
  reads: "Bricksight reads this tab as its app service principal.",
  needs: ["The app service principal of Bricksight is in the workspace admins group. The deploy script adds it."],
  who: "A workspace admin. Run the deploy script again, or add the app service principal to the admins group.",
};

const system = (schema: string): Need => ({
  reads: "Bricksight reads this tab as you, on the SQL warehouse of Bricksight.",
  needs: [
    "The SQL warehouse of Bricksight is set, and you have CAN USE on it.",
    "USE CATALOG on the catalog system.",
    `USE SCHEMA and SELECT on the schema ${schema}.`,
    "Your consent to the sql scope of the app. Open the app again to give it.",
  ],
  who: "A metastore admin gives the grants to an account group, for example bricksight-admins. A workspace admin sets the SQL warehouse. The setup guide, section 4, has the steps.",
});

export const NEEDS: Partial<Record<SectionName, Need>> = {
  identity: APP_SP,
  compute: APP_SP,
  jobs: APP_SP,
  secrets: APP_SP,
  ai: APP_SP,
  settings: APP_SP,
  uc: {
    reads: "Bricksight reads this tab as you. You see only the catalogs and items that you have access to.",
    needs: [
      "Your consent to the Unity Catalog scopes of the app. Open the app again to give it.",
      "USE CATALOG or BROWSE on each catalog that you want to see.",
      "For the grants and some details: CAN USE on the SQL warehouse of Bricksight.",
    ],
    who: "A metastore admin or the catalog owner gives the grants. A workspace admin sets the scopes and the SQL warehouse.",
  },
  zerotrust: system("system.access"),
  cost: system("system.billing"),
};

/** The text as one sentence that ends with one full stop. */
export function sentence(text: string): string {
  const t = text.trim().replace(/[.\s]+$/, "");
  return t ? `${t}.` : "";
}
