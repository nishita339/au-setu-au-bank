export interface AUSetuWidgetAttributes {
  "api-base"?: string;
  "brand-color"?: string;
  "accent-color"?: string;
  position?: "bottom-right" | "bottom-left";
}

declare global {
  interface HTMLElementTagNameMap {
    "au-setu-assistant": HTMLElement & AUSetuWidgetAttributes;
  }
}
