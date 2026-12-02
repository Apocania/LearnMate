import {
  BookOutlined,
  DeleteOutlined,
  EditOutlined,
  FileAddOutlined,
  PlusOutlined,
  TeamOutlined,
  UserAddOutlined
} from "@ant-design/icons";
import { Alert, Button, Card, Col, Empty, Form, Input, Modal, Pagination, Popconfirm, Row, Select, Space, Spin, Tag, Typography, message } from "antd";
import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";

import { Course, deleteCourse, enrollCourse, leaveCourse, pageCourses, updateCourse } from "../api/courses";
import { PageHeader } from "../components/PageHeader";
import { formatCourseStatus } from "../shared/utils/displayText";
import { useCurrentUser } from "../shared/utils/useCurrentUser";

type CourseFormValues = {
  title: string;
  description: string;
  status: string;
};

export function CourseListPage() {
  const navigate = useNavigate();
  const [form] = Form.useForm<CourseFormValues>();
  const [courses, setCourses] = useState<Course[]>([]);
  const [searchParams, setSearchParams] = useSearchParams();
  const keyword = (searchParams.get("q") ?? "").slice(0, 100);
  const rawPage = Number(searchParams.get("page") ?? "1");
  const page = Number.isInteger(rawPage) && rawPage >= 1 && rawPage <= 100000 ? rawPage : 1;
  const [total, setTotal] = useState(0);
  const [loadError, setLoadError] = useState("");
  const [refreshVersion, setRefreshVersion] = useState(0);
  const [pendingCourseId, setPendingCourseId] = useState<number | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const [editingCourse, setEditingCourse] = useState<Course | null>(null);
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const currentUser = useCurrentUser();
  const isMentor = currentUser?.role === "mentor";
  const isStudent = currentUser?.role === "student";

  function refreshCourses() {
    setRefreshVersion((value) => value + 1);
  }

  function changeSearch(nextPage: number, query = keyword) {
    setSearchParams({ ...(query ? { q: query } : {}), ...(nextPage > 1 ? { page: String(nextPage) } : {}) });
  }

  useEffect(() => {
    const controller = new AbortController();
    setIsLoading(true);
    setLoadError("");
    setCourses([]);
    void pageCourses(page, keyword, controller.signal).then((result) => {
      if (controller.signal.aborted) return;
      setCourses(result.items);
      setTotal(result.total);
      if (result.page !== page) {
        setSearchParams({ ...(keyword ? { q: keyword } : {}), page: String(result.page) }, { replace: true });
      }
    }).catch((error: unknown) => {
      if (!controller.signal.aborted) setLoadError(error instanceof Error ? error.message : "课程加载失败");
    }).finally(() => {
      if (!controller.signal.aborted) setIsLoading(false);
    });
    return () => controller.abort();
  }, [page, keyword, currentUser?.id, currentUser?.role, refreshVersion, setSearchParams]);

  function openEditModal(course: Course) {
    setEditingCourse(course);
    form.setFieldsValue({
      title: course.title,
      description: course.description,
      status: course.status
    });
    setIsModalOpen(true);
  }

  async function handleSubmit(values: CourseFormValues) {
    if (!editingCourse) {
      return;
    }
    setIsSaving(true);
    try {
      await updateCourse(editingCourse.id, values);
      message.success("课程已更新");
      setIsModalOpen(false);
      await refreshCourses();
    } catch (error) {
      message.error(error instanceof Error ? error.message : "操作失败");
    } finally {
      setIsSaving(false);
    }
  }

  async function handleDelete(courseId: number) {
    try {
      await deleteCourse(courseId);
      message.success("课程已删除");
      await refreshCourses();
    } catch (error) {
      message.error(error instanceof Error ? error.message : "删除失败");
    }
  }

  async function handleToggleEnrollment(course: Course) {
    if (!isStudent) {
      message.info("请使用学生身份登录后再选课");
      return;
    }

    setPendingCourseId(course.id);
    try {
      if (course.joined_by_me) {
        await leaveCourse(course.id);
        message.success("已退出课程");
      } else {
        await enrollCourse(course.id);
        message.success("已加入课程");
      }
      await refreshCourses();
    } catch (error) {
      message.error(error instanceof Error ? error.message : "选课操作失败");
    } finally {
      setPendingCourseId(null);
    }
  }

  return (
    <>
      <PageHeader title="课程中心" description="浏览课程、查看详情并完成选课。" />
      <Card className="toolbar-card">
        <Space wrap>
          <Input.Search
            allowClear
            onChange={(event) => { if (!event.target.value) changeSearch(1, ""); }}
            onSearch={(value) => changeSearch(1, value.trim().slice(0, 100))}
            enterButton="搜索"
            maxLength={100}
            aria-label="搜索课程"
            key={keyword}
            placeholder="搜索课程、教师或关键词"
            style={{ width: "min(320px, 100%)" }}
            defaultValue={keyword}
          />
          {isMentor ? (
            <Button icon={<PlusOutlined />} onClick={() => navigate("/courses/new")} type="primary">
              创建课程
            </Button>
          ) : null}
          {isMentor ? (
            <Button icon={<FileAddOutlined />} onClick={() => navigate("/files")}>
              课件管理
            </Button>
          ) : null}
        </Space>
      </Card>
      {loadError ? <Alert type="error" title="课程加载失败" description={loadError} showIcon
        action={<Button onClick={refreshCourses}>重试</Button>} /> : null}
      <Spin spinning={isLoading} tip="正在加载课程...">
      <div aria-busy={isLoading} style={{ minHeight: 240 }}>
      {!isLoading && !loadError && courses.length === 0 ? <Empty description={keyword ? "没有找到匹配的课程，试试其他关键词" : "暂时没有可浏览的课程"} /> : null}
      <Row className="section-row" gutter={[16, 16]}>
        {courses.map((course) => (
          <Col key={course.id} lg={8} md={12} xs={24}>
            <Card
              actions={[
                isStudent ? (
                  <Button icon={<UserAddOutlined />} key="enroll" loading={pendingCourseId === course.id} disabled={pendingCourseId !== null} onClick={() => void handleToggleEnrollment(course)} type="link">
                    {course.joined_by_me ? "退出课程" : "加入课程"}
                  </Button>
                ) : null,
                isMentor && currentUser?.id === course.teacher_id ? (
                  <Button icon={<EditOutlined />} key="edit" onClick={() => openEditModal(course)} type="link">
                    编辑
                  </Button>
                ) : null,
                isMentor && currentUser?.id === course.teacher_id ? (
                  <Popconfirm
                    cancelText="取消"
                    key="delete"
                    okText="删除"
                    onConfirm={() => void handleDelete(course.id)}
                    title="确认删除这门课程？"
                  >
                    <Button danger icon={<DeleteOutlined />} type="link">
                      删除
                    </Button>
                  </Popconfirm>
                ) : null
              ].filter(Boolean)}
              className="course-card course-center-card"
              loading={isLoading}
            >
              <Space direction="vertical" size={12}>
                <BookOutlined className="card-icon" />
                <Typography.Title level={4}>{course.title}</Typography.Title>
                <Typography.Text type="secondary">{course.description}</Typography.Text>
                <Space wrap>
                  {isMentor ? (
                    <Tag color={course.status === "published" ? "green" : "default"}>
                      {formatCourseStatus(course.status)}
                    </Tag>
                  ) : null}
                  {course.joined_by_me ? <Tag color="blue">已加入</Tag> : null}
                  <Tag color="cyan">{course.enrollment_count} 人学习</Tag>
                </Space>
                <Typography.Text className="course-teacher" type="secondary">
                  <TeamOutlined /> {course.teacher_name}
                </Typography.Text>
                <Button onClick={() => navigate(`/courses/${course.id}`)} type="link">
                  查看详情
                </Button>
              </Space>
            </Card>
          </Col>
        ))}
      </Row>
      </div>
      </Spin>
      {!loadError && total > 0 ? <Pagination current={page} pageSize={12} total={total} responsive showSizeChanger={false}
        disabled={isLoading} onChange={(value) => changeSearch(value)} showTotal={(value) => `共 ${value} 门课程`}
        style={{ marginTop: 24, marginBottom: 24, display: "flex", justifyContent: "center", flexWrap: "wrap" }} /> : null}

      <Modal
        className="course-edit-modal"
        confirmLoading={isSaving}
        destroyOnHidden
        cancelText="取消"
        okText="保存修改"
        onCancel={() => setIsModalOpen(false)}
        onOk={() => form.submit()}
        open={isModalOpen}
        title="编辑课程"
      >
        <Form className="course-form polished-form" form={form} layout="vertical" onFinish={handleSubmit}>
          <Form.Item label="课程名称" name="title" rules={[{ required: true, message: "请输入课程名称" }]}>
            <Input placeholder="例如：机器学习基础" />
          </Form.Item>
          <Form.Item label="课程说明" name="description" rules={[{ required: true, message: "请输入课程说明" }]}>
            <Input.TextArea autoSize={{ minRows: 4, maxRows: 8 }} placeholder="介绍课程目标、内容和适合人群" />
          </Form.Item>
          <Form.Item label="状态" name="status" rules={[{ required: true }]}>
            <Select
              options={[
                { label: "已发布", value: "published" },
                { label: "草稿", value: "draft" }
              ]}
            />
          </Form.Item>
        </Form>
      </Modal>
    </>
  );
}
