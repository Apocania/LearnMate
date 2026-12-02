import { Button, Result, Space } from "antd";

export function RouteErrorPage() {
  return <main style={{ maxWidth: 720, margin: "10vh auto", padding: 24 }}>
    <Result status="warning" title="页面暂时无法加载" subTitle="可能是连接中断或页面刚刚更新。你可以重新加载，或返回课程中心。"
      extra={<Space wrap><Button type="primary" onClick={() => window.location.reload()}>重新加载</Button>
        <Button href="/courses">返回课程中心</Button></Space>} />
  </main>;
}

export function NotFoundPage() {
  return <Result status="404" title="页面不存在" subTitle="这个链接可能已经失效，换个入口继续学习吧。"
    extra={<Button type="primary" href="/courses">前往课程中心</Button>} />;
}
