import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ResponseStudy } from "./ResponseStudy";

describe("ResponseStudy", () => {
  it("states the missing primary evidence and discloses both error denominators", () => {
    const request = vi.spyOn(globalThis, "fetch");
    try {
      const { container } = render(<ResponseStudy />);
      expect(screen.getByText(/Awake paralysis remains untested/)).toBeVisible();
      expect(screen.getByText(/28 of 58 return/)).toBeVisible();
      expect(screen.getByText(/0.629/)).toBeVisible();
      fireEvent.change(screen.getByLabelText("Study endpoint"), { target: { value: "moaas" } });
      expect(screen.getByText(/22 of 67 high-response/)).toBeVisible();
      expect(screen.queryByText(/28 of 58 return/)).toBeNull();
      expect(screen.getByText(/Clinical output withheld/)).toBeVisible();
      expect(container.querySelector("input,form,a,iframe,video")).toBeNull();
      expect(request).not.toHaveBeenCalled();
    } finally {
      request.mockRestore();
    }
  });
});
