// The jobs of the others of a team: a list apart, only for who manages a shared project, and a job that is seen and not changed.
import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { json, serve } from "@queve/ui-kit/testing";
import { JobPage, JobsPage } from "./Jobs";
import { texts } from "./texts";

const job = (id: string, more = {}) => ({ id, title: `Job ${id}`, status: "completed", status_label: "Completed", type_label: "Images", url: `/p/1/jobs/${id}`,
  error: null, created_at: 1, finished_at: 2, expires_at: 3, results: ["png"], result_labels: {}, progress: { percent: 100 }, links: { result: `/result/${id}?` }, ...more });
const theirs = job("b", { theirs: true, by: "Luis" });
const server = () => serve((request) => json(request.url === "/frame/jobs/b" ? theirs
  : { jobs: request.url.includes("team=1") ? [theirs] : [job("a")], has_more: false, team: request.url.includes("team=1") }));

it("shows the ones of the team under one's own, with who ordered each one", async () => {
  server();
  render(<JobsPage project="1" manages />);
  expect(await screen.findByText("Job a")).toBeVisible();
  expect(await screen.findByText("Job b")).toBeVisible();
  expect(screen.getByText(/Luis/)).toBeVisible();
  expect(screen.getByRole("heading", { name: texts.jobs.team })).toBeVisible();
});

it("does not ask for them for a consumer", async () => {
  const asked = server();
  render(<JobsPage project="1" />);
  await screen.findByText("Job a");
  expect(asked).toHaveLength(1);
  expect(screen.queryByText("Job b")).toBeNull();
});

it("the one of another person is downloaded, and not deleted", async () => {
  server();
  render(<JobPage id="b" project="1" named={() => undefined} leave={() => undefined} />);
  expect(await screen.findByText("Luis")).toBeVisible();
  expect(screen.getByRole("link", { name: "PNG" })).toHaveAttribute("href", "/result/b?&format=png");
  expect(screen.queryByRole("button", { name: texts.jobs.delete })).toBeNull();
});
