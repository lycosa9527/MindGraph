import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const extensionRoot = path.resolve(__dirname, "..");
const repoRoot = path.resolve(__dirname, "../..");

/**
 * @param {string} relPath
 * @param {string} exportName
 */
function loadModule(relPath, exportName) {
  const abs = path.resolve(extensionRoot, relPath);
  const code = fs.readFileSync(abs, "utf8");
  const fn = new Function("globalThis", "self", `${code}\nreturn globalThis.${exportName};`);
  return fn(globalThis, globalThis);
}

describe("seminar send classification", () => {
  const send = loadModule("capture/seminar-send.js", "MindGraphSeminarSend");

  it("keeps courseware as files and a film as a link", () => {
    expect(send.classifySmartEduSendAsset({ downloadUrl: "https://cdn.example/a.pdf", format: "pdf", localKind: "pdf" })).toBe("document");
    expect(send.classifySmartEduSendAsset({ downloadUrl: "https://cdn.example/a.pptx", format: "pptx", title: "课件" })).toBe("document");
    expect(send.classifySmartEduSendAsset({ downloadUrl: "https://cdn.example/a.docx", format: "docx" })).toBe("document");
    expect(send.classifySmartEduSendAsset({ downloadUrl: "https://cdn.example/a.m3u8", format: "href-m3u8", localKind: "m3u8" })).toBe("video");
    expect(send.classifySmartEduSendAsset({ downloadUrl: "https://cdn.example/a.mp4", format: "mp4" })).toBe("video");
    expect(send.classifySmartEduSendAsset({ downloadUrl: "https://cdn.example/a.vtt", format: "vtt", title: "字幕" })).toBe("subtitle");
    expect(send.classifySmartEduSendAsset({ downloadUrl: "https://cdn.example/a.jpg", format: "image" })).toBe("skip");
  });

  it("turns a caption file into plain lines and keeps the lesson link", () => {
    const plain = send.plainTextFromSubtitle("WEBVTT\n\n1\n00:00:01.000 --> 00:00:02.000\n平行四边形\n");
    expect(plain).toBe("平行四边形");
    const message = send.buildSeminarVideoMessage("特殊平行四边形", "https://basic.smartedu.cn/lesson", plain);
    expect(message).toContain("https://basic.smartedu.cn/lesson");
    expect(message).toContain("平行四边形");
    expect(message.startsWith("特殊平行四边形")).toBe(true);
  });

  it("builds a video share card with the lesson link and poster", () => {
    const card = send.buildSeminarVideoCard(
      "我是中国人",
      "https://basic.smartedu.cn/syncClassroom/classActivity?activityId=abc",
      "https://cdn.example/poster.jpg",
    );
    expect(card.startsWith("[[seminar-video]]\n")).toBe(true);
    const payload = JSON.parse(card.slice(card.indexOf("\n") + 1));
    expect(payload.title).toBe("我是中国人");
    expect(payload.url).toContain("basic.smartedu.cn");
    expect(payload.thumbnail).toBe("https://cdn.example/poster.jpg");
    expect(send.buildSeminarVideoCard("x", "not a url", "")).toBe("");
  });

  it("reads a subtitle playlist from the film master", () => {
    const master = '#EXTM3U\n#EXT-X-MEDIA:TYPE=SUBTITLES,GROUP-ID="sub",NAME="中文",URI="subs/zh.m3u8"\n';
    expect(send.subtitlePlaylistUrls(master, "https://cdn.example/film.m3u8")).toEqual([
      "https://cdn.example/subs/zh.m3u8",
    ]);
  });

  it("uploads the courseware the teacher pointed at", () => {
    loadModule("doc-extract/smartedu/models.js", "MindGraphDocExtract");
    const meta = loadModule("doc-extract/smartedu/metadata.js", "MindGraphDocExtract");
    const target = loadModule("capture/seminar-target.js", "MindGraphSeminarTarget");
    const detail = JSON.parse(
      fs.readFileSync(path.join(repoRoot, "tests/fixtures/doc-extract/smartedu/class_activity_b45c766e.json"), "utf8"),
    );
    const assets = meta.extractAssetsFromDetailJson(detail, "");
    const courseware = send.matchSeminarDocument(assets, { resourceKey: "coursewares" });
    const design = send.matchSeminarDocument(assets, { resourceKey: "lesson_plandesign" });
    const task = send.matchSeminarDocument(assets, { resourceKey: "learning_task" });
    expect(courseware.downloadUrl).toContain("/coursewares/");
    expect(courseware.downloadUrl).toContain("pdf.pdf");
    expect(design.downloadUrl).toContain("/lesson_plandesign/");
    expect(task.downloadUrl).toContain("/task_list/");
    expect(send.matchSeminarDocument(assets, {})).toBeNull();
    const film = "https://r1-ndr-private.ykt.cbern.com.cn/edu_product/esp/video_courses/4a045183-eef8-2984-b2d9-be2385e63726.t/frame.jpg";
    const slide = "https://r1-ndr-private.ykt.cbern.com.cn/edu_product/esp/coursewares/d06fc944-a852-a859-98c7-6a84527a3574.t/zh-CN/transcode/image/1.jpg";
    expect(target.classifySeminarView({
      host: "basic.smartedu.cn",
      urls: [slide],
      player: true,
      coversVideo: true,
      largePoster: true,
      poster: slide,
    }).kind).toBe("document");
    expect(target.classifySeminarView({
      host: "basic.smartedu.cn",
      urls: [film],
      poster: film,
      largePoster: true,
    })).toMatchObject({ kind: "video" });
    expect(target.classifySeminarView({
      host: "basic.smartedu.cn",
      labels: ["学习任务单"],
      largePoster: true,
      player: true,
    }).resourceKey).toBe("learning_task");
    expect(target.classifySeminarView({
      host: "basic.smartedu.cn",
      largePoster: true,
      poster: "https://cdn.example/poster.jpg",
    }).kind).toBe("video");
    expect(target.classifySeminarView({
      host: "basic.smartedu.cn",
      selectedLabel: "教学设计",
      largePoster: true,
      poster: "https://cdn.example/page.jpg",
    })).toMatchObject({ kind: "document", resourceKey: "lesson_plandesign" });
    expect(target.classifySeminarView({
      host: "basic.smartedu.cn",
      labels: ["教学设计"],
      largePoster: true,
      poster: "blob:https://basic.smartedu.cn/page",
    }).resourceKey).toBe("lesson_plandesign");
    const encoded = "https://basic.smartedu.cn/pdfjs/web/viewer.html?file="
      + encodeURIComponent(courseware.downloadUrl);
    expect(target.classifySeminarView({ urls: [encoded] })).toMatchObject({
      kind: "document",
      resourceKey: "coursewares",
    });
  });

  it("reads an exercise stem and keeps the topic with the page link", () => {
    const target = loadModule("capture/seminar-target.js", "MindGraphSeminarTarget");
    const stem = send.questionPlainText({
      content: {
        items: [{ prompt: "<p>抛一枚硬币，正面朝上的概率是？</p><p>A. 1/2</p><p>B. 1/3</p>" }],
      },
    });
    expect(stem).toContain("正面朝上");
    expect(stem).toContain("A. 1/2");
    const message = send.buildSeminarQuestionMessage(
      "数学进阶练习 · 概率",
      stem,
      "https://basic.smartedu.cn/myPaper/onlineJudge/knowledgeExercise?topicId=8249ae2e-37d5-4d69-adc1-536a1d398dc7",
    );
    expect(message.startsWith("数学进阶练习 · 概率")).toBe(true);
    expect(message).toContain("https://basic.smartedu.cn/myPaper/onlineJudge/knowledgeExercise");
    expect(target.classifySeminarView({
      host: "basic.smartedu.cn",
      questionId: "8249ae2e-37d5-4d69-adc1-536a1d398dc7",
      questionText: stem,
      player: true,
      largePoster: true,
      coversVideo: true,
    }).kind).toBe("question");
  });

  it("classifies a real lesson into courseware and one film", () => {
    loadModule("doc-extract/smartedu/models.js", "MindGraphDocExtract");
    const meta = loadModule("doc-extract/smartedu/metadata.js", "MindGraphDocExtract");
    const detail = JSON.parse(
      fs.readFileSync(path.join(repoRoot, "tests/fixtures/doc-extract/smartedu/class_activity_b45c766e.json"), "utf8"),
    );
    const assets = meta.extractAssetsFromDetailJson(detail, "");
    const kinds = assets.map((asset) => send.classifySmartEduSendAsset(asset));
    expect(kinds.filter((kind) => kind === "document").length).toBeGreaterThan(0);
    expect(kinds.filter((kind) => kind === "video").length).toBeGreaterThan(0);
  });
});
