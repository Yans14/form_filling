import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { LoginPage } from "./login-page";

const { apiMock } = vi.hoisted(() => ({
  apiMock: {
    me: vi.fn(),
    listSessionUsers: vi.fn(),
    login: vi.fn(),
  },
}));

vi.mock("../lib/api", () => ({
  api: apiMock,
  ApiError: class ApiError extends Error {
    status: number;

    constructor(message: string, status: number) {
      super(message);
      this.status = status;
    }
  },
}));

describe("LoginPage", () => {
  beforeEach(() => {
    apiMock.me.mockResolvedValue(null);
    apiMock.listSessionUsers.mockResolvedValue({
      users: [
        { id: "user-admin", name: "Nora Stein", email: "nora@example.com", role: "admin" },
        { id: "user-lawyer", name: "Julian Park", email: "julian@example.com", role: "lawyer" },
      ],
    });
    apiMock.login.mockResolvedValue({ user: { id: "user-lawyer" } });
  });

  it("loads the seeded users and submits the chosen sign-in", async () => {
    const queryClient = new QueryClient({
      defaultOptions: {
        queries: {
          retry: false,
        },
      },
    });
    const user = userEvent.setup();

    render(
      <MemoryRouter>
        <QueryClientProvider client={queryClient}>
          <LoginPage />
        </QueryClientProvider>
      </MemoryRouter>,
    );

    await user.click(await screen.findByText("Julian Park"));
    await user.click(screen.getByRole("button", { name: /enter workspace/i }));

    expect(apiMock.login).toHaveBeenCalledWith("user-lawyer");
  });
});
