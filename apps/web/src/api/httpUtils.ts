export function buildRequestHeaders(token: string | null, supplied?: HeadersInit, isFormData = false) {
  const headers = new Headers(supplied);
  if (!isFormData && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  if (token && !headers.has("Authorization")) headers.set("Authorization", `Bearer ${token}`);
  return headers;
}

export function apiErrorMessage(detail: unknown, status: number): string {
  if (typeof detail === "string" && detail.trim()) return detail;
  if (Array.isArray(detail)) {
    const fields: Record<string, string> = { title: "标题", description: "说明", content: "内容", username: "用户名", password: "密码", page: "页码", page_size: "分页大小" };
    const messages = detail.slice(0, 3).map((issue: unknown) => {
      if (!issue || typeof issue !== "object") return "请求内容不符合要求";
      const item = issue as { loc?: unknown[]; msg?: unknown };
      const field = Array.isArray(item.loc) ? String(item.loc.at(-1) ?? "") : "";
      return `${fields[field] ?? "输入内容"}：${typeof item.msg === "string" ? item.msg : "请检查填写格式"}`;
    });
    if (messages.length) return messages.join("；");
  }
  return status >= 500 ? "服务暂时不可用，请稍后重试" : `请求未完成（${status}）`;
}
