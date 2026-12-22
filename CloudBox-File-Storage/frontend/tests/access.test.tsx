// @vitest-environment jsdom
import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { Access } from "../src/access";
import { bytes } from "../src/api";
describe("CloudBox", () => {
  it("labels account fields", () => {
    render(
      <MemoryRouter>
        <Access page="register" />
      </MemoryRouter>,
    );
    expect(screen.getByLabelText("Email address").getAttribute("type")).toBe(
      "email",
    );
    expect(screen.getByLabelText("Password").getAttribute("minlength")).toBe(
      "10",
    );
  });
  it("formats byte counts", () => {
    expect(bytes(5242880)).toBe("5 MB");
  });
});
