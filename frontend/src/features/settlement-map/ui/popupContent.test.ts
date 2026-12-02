import { point } from "@/testing/fixtures";
import { popupContent } from "./popupContent";

describe("popupContent", () => {
  it("writes names as text, never as HTML", () => {
    const root = popupContent(point({ name: "<img src=x onerror=alert(1)>" }), "mugla");
    expect(root.querySelector("img")).toBeNull();
    expect(root.querySelector("strong")?.textContent).toBe("<img src=x onerror=alert(1)>");
  });

  it("links to the settlement page", () => {
    const root = popupContent(point(), "mugla");
    expect(root.querySelector("a")?.getAttribute("href")).toBe("/yerlesim/mugla/datca/mesudiye");
    expect(root.querySelectorAll("li")).toHaveLength(3);
  });
});
