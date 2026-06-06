# 故障排除与FAQ

<cite>
**本文档引用的文件**
- [main.py](file://main.py)
- [requirements.txt](file://requirements.txt)
- [src/browser/driver.py](file://src/browser/driver.py)
- [src/browser/query.py](file://src/browser/query.py)
- [src/captcha/slider.py](file://src/captcha/slider.py)
- [src/server/api.py](file://src/server/api.py)
- [files/config.json](file://files/config.json)
- [test_api.py](file://test_api.py)
</cite>

## 目录
1. [简介](#简介)
2. [项目结构](#项目结构)
3. [核心组件](#核心组件)
4. [架构概览](#架构概览)
5. [详细组件分析](#详细组件分析)
6. [依赖分析](#依赖分析)
7. [性能考虑](#性能考虑)
8. [故障排除指南](#故障排除指南)
9. [结论](#结论)
10. [附录](#附录)

## 简介
本项目是一个自动化特种设备证书检查器，通过Selenium WebDriver自动访问指定查询页面，填写证书号码并处理滑动验证码，最终返回查询结果。项目采用模块化设计，包含浏览器驱动管理、页面查询逻辑、验证码识别处理和HTTP服务接口等核心组件。

## 项目结构
项目采用清晰的模块化组织结构，主要分为以下几个部分：

```mermaid
graph TB
subgraph "核心应用"
M[main.py<br/>主入口]
CFG[files/config.json<br/>配置文件]
end
subgraph "浏览器层"
DRV[src/browser/driver.py<br/>驱动管理]
QRY[src/browser/query.py<br/>页面查询]
end
subgraph "验证码处理"
CAP[src/captcha/slider.py<br/>滑块识别]
end
subgraph "服务层"
API[src/server/api.py<br/>HTTP服务]
end
subgraph "依赖管理"
REQ[requirements.txt<br/>依赖包]
end
subgraph "工具脚本"
TST[test_api.py<br/>API测试]
end
M --> DRV
M --> QRY
M --> CAP
M --> API
M --> CFG
API --> REQ
DRV --> REQ
QRY --> REQ
CAP --> REQ
```

**图表来源**
- [main.py:1-318](file://main.py#L1-L318)
- [src/browser/driver.py:1-130](file://src/browser/driver.py#L1-L130)
- [src/browser/query.py:1-102](file://src/browser/query.py#L1-L102)
- [src/captcha/slider.py:1-1475](file://src/captcha/slider.py#L1-L1475)
- [src/server/api.py:1-158](file://src/server/api.py#L1-L158)

**章节来源**
- [main.py:1-318](file://main.py#L1-L318)
- [requirements.txt:1-5](file://requirements.txt#L1-L5)

## 核心组件
项目的核心组件包括：

### 1. 主入口模块
- 负责应用程序初始化、日志配置和资源清理
- 管理浏览器驱动生命周期
- 启动HTTP服务并处理查询请求

### 2. 浏览器驱动管理
- 支持Windows和Linux平台
- 自动检测Linux无桌面环境并启用headless模式
- 配置Chrome启动参数以绕过自动化检测

### 3. 页面查询逻辑
- 打开查询页面并等待页面加载完成
- 使用JavaScript批量填写24位证书号码
- 触发查询按钮并处理验证码弹窗

### 4. 验证码识别处理
- 多算法融合的缺口位置识别
- 生成模拟人类拖动轨迹
- 多重验证确保识别准确性

### 5. HTTP服务接口
- 提供REST API接口
- 支持并发请求处理
- 健康检查功能

**章节来源**
- [main.py:106-241](file://main.py#L106-L241)
- [src/browser/driver.py:53-130](file://src/browser/driver.py#L53-L130)
- [src/browser/query.py:90-102](file://src/browser/query.py#L90-L102)
- [src/captcha/slider.py:1392-1475](file://src/captcha/slider.py#L1392-L1475)
- [src/server/api.py:20-158](file://src/server/api.py#L20-L158)

## 架构概览
系统采用分层架构设计，各组件职责明确，耦合度低：

```mermaid
sequenceDiagram
participant Client as 客户端
participant API as HTTP服务
participant Main as 主入口
participant Driver as 浏览器驱动
participant Query as 页面查询
participant Captcha as 验证码处理
Client->>API : POST /query
API->>Main : 调用查询函数
Main->>Driver : 创建驱动实例
Main->>Query : 执行查询流程
Query->>Driver : 打开查询页面
Query->>Driver : 填写证书号码
Query->>Driver : 点击查询按钮
Driver->>Captcha : 处理验证码
Captcha->>Driver : 识别缺口位置
Captcha->>Driver : 拖动滑块
Driver-->>Main : 返回查询结果
Main-->>API : 返回JSON响应
API-->>Client : HTTP响应
```

**图表来源**
- [main.py:117-234](file://main.py#L117-L234)
- [src/server/api.py:58-88](file://src/server/api.py#L58-L88)
- [src/browser/query.py:90-102](file://src/browser/query.py#L90-L102)
- [src/captcha/slider.py:1392-1475](file://src/captcha/slider.py#L1392-L1475)

## 详细组件分析

### 浏览器驱动组件分析
浏览器驱动组件是整个系统的基础，负责管理Chrome浏览器实例：

```mermaid
classDiagram
class DriverManager {
+create_driver() webdriver.Chrome
+_get_chrome_paths() tuple
+_is_linux_headless() bool
-chrome_path : str
-chromedriver_path : str
}
class ChromeOptions {
+binary_location : str
+page_load_strategy : str
+add_argument()
+add_experimental_option()
}
class WebDriver {
+execute_cdp_cmd()
+find_element()
+quit()
}
DriverManager --> ChromeOptions : "配置"
DriverManager --> WebDriver : "创建"
ChromeOptions --> WebDriver : "初始化"
```

**图表来源**
- [src/browser/driver.py:53-130](file://src/browser/driver.py#L53-L130)

#### 关键特性
- **跨平台支持**：Windows和Linux双平台适配
- **自动化检测绕过**：通过CDP命令重写navigator.webdriver属性
- **headless模式**：Linux无桌面环境自动启用
- **性能优化**：page_load_strategy设置为"none"加速启动

**章节来源**
- [src/browser/driver.py:18-129](file://src/browser/driver.py#L18-L129)

### 页面查询组件分析
页面查询组件负责与目标网站进行交互：

```mermaid
flowchart TD
Start([开始查询]) --> OpenPage["打开查询页面"]
OpenPage --> WaitLoad["等待页面加载完成"]
WaitLoad --> FillNumber["JavaScript批量填写证书号码"]
FillNumber --> ClickButton["点击查询按钮"]
ClickButton --> WaitCaptcha["等待验证码弹窗"]
WaitCaptcha --> Success["查询成功"]
WaitCaptcha --> Fail["验证码处理失败"]
Fail --> Retry["重试机制"]
Retry --> WaitCaptcha
Success --> End([结束])
```

**图表来源**
- [src/browser/query.py:23-102](file://src/browser/query.py#L23-L102)

#### 性能优化策略
- **JavaScript批量操作**：避免72次WebDriver往返调用
- **显式等待机制**：使用WebDriverWait替代固定sleep
- **页面加载策略**：page_load_strategy="none"加速启动

**章节来源**
- [src/browser/query.py:39-102](file://src/browser/query.py#L39-L102)

### 验证码识别组件分析
验证码识别是系统的核心难点，采用了多算法融合策略：

```mermaid
flowchart TD
Start([开始识别]) --> GetImages["获取背景图和拼图块"]
GetImages --> Method1["Alpha通道形状匹配"]
GetImages --> Method2["纹理匹配(Laplacian)"]
GetImages --> Method3["局部对比度检测"]
GetImages --> Method4["颜色直方图匹配"]
GetImages --> Method5["灰色遮罩检测"]
GetImages --> Method6["暗度检测"]
Method1 --> Vote["投票聚类"]
Method2 --> Vote
Method3 --> Vote
Method4 --> Vote
Method5 --> Vote
Method6 --> Vote
Vote --> Decision["综合决策"]
Decision --> Track["生成拖动轨迹"]
Track --> Drag["拖动滑块"]
Drag --> Check["结果验证"]
Check --> Success["识别成功"]
Check --> Fail["识别失败"]
Fail --> Refresh["刷新验证码"]
Refresh --> GetImages
```

**图表来源**
- [src/captcha/slider.py:146-1075](file://src/captcha/slider.py#L146-L1075)

#### 算法特点
- **多算法融合**：8种不同的识别算法相互验证
- **投票机制**：位置相近的结果进行聚类投票
- **置信度评估**：基于算法可靠性和一致性评估
- **人工验证**：支持用户手动确认和修正

**章节来源**
- [src/captcha/slider.py:146-1475](file://src/captcha/slider.py#L146-L1475)

### HTTP服务组件分析
HTTP服务组件提供REST API接口：

```mermaid
classDiagram
class QueryHandler {
+do_POST()
+do_GET()
+_handle_query()
+_send_response()
-query_func : Callable
}
class ThreadingHTTPServer {
+daemon_threads : bool
+serve_forever()
}
class HTTPServer {
+server_forever()
}
QueryHandler --> ThreadingHTTPServer : "继承"
ThreadingHTTPServer --|> HTTPServer : "混入"
```

**图表来源**
- [src/server/api.py:20-158](file://src/server/api.py#L20-L158)

#### 接口规范
- **查询接口**：POST /query，请求体包含cert_number字段
- **健康检查**：GET /health，返回{"status":"ok"}
- **并发处理**：支持多线程并发请求
- **错误处理**：完善的异常捕获和错误响应

**章节来源**
- [src/server/api.py:20-158](file://src/server/api.py#L20-L158)

## 依赖分析
项目依赖关系清晰，主要依赖第三方库：

```mermaid
graph TB
subgraph "核心依赖"
SELENIUM[selenium==4.44.0]
PIL[Pillow==12.2.0]
OPENCV[opencv-python==4.12.0.88]
NUMPY[numpy==2.2.6]
end
subgraph "项目模块"
MAIN[main.py]
DRIVER[src/browser/driver.py]
QUERY[src/browser/query.py]
CAPTCHA[src/captcha/slider.py]
API[src/server/api.py]
end
MAIN --> SELENIUM
DRIVER --> SELENIUM
QUERY --> SELENIUM
CAPTCHA --> PIL
CAPTCHA --> OPENCV
CAPTCHA --> NUMPY
API --> SELENIUM
```

**图表来源**
- [requirements.txt:1-5](file://requirements.txt#L1-L5)
- [main.py:17-22](file://main.py#L17-L22)

**章节来源**
- [requirements.txt:1-5](file://requirements.txt#L1-L5)

## 性能考虑
系统在多个层面进行了性能优化：

### 1. 启动性能优化
- **page_load_strategy="none"**：不等待页面完全加载，显著减少启动时间
- **headless模式**：Linux无桌面环境下的轻量级运行
- **CDP命令优化**：重写navigator.webdriver属性避免额外检测开销

### 2. 查询性能优化
- **JavaScript批量操作**：24个输入框一次性设置，避免多次WebDriver调用
- **显式等待机制**：元素出现即刻响应，避免固定延时等待
- **智能重试策略**：验证码失败时快速刷新，避免长时间等待

### 3. 验证码识别优化
- **多算法投票**：提高识别准确性的同时保持响应速度
- **置信度评估**：避免低置信度结果的二次处理
- **图片一致性检查**：防止页面自动刷新导致的识别失败

## 故障排除指南

### 浏览器驱动相关问题

#### ChromeDriver版本不兼容
**症状表现**：
- 启动时抛出"FileNotFoundError"异常
- 驱动初始化失败
- 日志显示Chrome或ChromeDriver文件不存在

**诊断步骤**：
1. 检查Chrome和ChromeDriver版本匹配情况
2. 验证文件路径是否正确
3. 确认文件权限设置

**解决方案**：
```bash
# 检查Chrome版本
files/chrome/chrome.exe --version

# 检查ChromeDriver版本  
files/chromedriver/chromedriver.exe --version

# 验证文件存在性
dir files/chrome/chrome.exe
dir files/chromedriver/chromedriver.exe
```

**预防措施**：
- 确保Chrome和ChromeDriver版本一致
- 在Linux环境下使用对应的驱动程序
- 定期更新驱动程序版本

**章节来源**
- [src/browser/driver.py:70-74](file://src/browser/driver.py#L70-L74)

#### 驱动启动失败
**症状表现**：
- 程序启动时报错
- 浏览器无法正常启动
- 日志显示驱动初始化异常

**诊断步骤**：
1. 检查系统环境变量
2. 验证Chrome安装完整性
3. 确认系统权限设置

**解决方案**：
```python
# 检查Linux桌面环境
import os
display = os.environ.get("DISPLAY")
print(f"DISPLAY: {display}")

# 检查Chrome路径
from pathlib import Path
chrome_path = Path("files/chrome/chrome.exe").resolve()
print(f"Chrome路径: {chrome_path.exists()}")
```

**章节来源**
- [src/browser/driver.py:28-38](file://src/browser/driver.py#L28-L38)

### 验证码识别问题

#### 识别失败率高
**症状表现**：
- 验证码识别成功率低
- 多次重试后仍无法通过
- 日志显示"识别无把握"

**诊断步骤**：
1. 检查验证码图片质量
2. 分析识别算法日志
3. 验证置信度阈值设置

**解决方案**：
```python
# 调整置信度阈值
# 在src/captcha/slider.py中修改阈值
min_confidence = 0.25  # 默认值
# 可调整为0.3或更高

# 增加重试次数
max_retries = 6  # 默认值
# 可调整为8或更高
```

**章节来源**
- [src/captcha/slider.py:1105-1107](file://src/captcha/slider.py#L1105-L1107)

#### 算法不适应新验证码
**症状表现**：
- 新出现的验证码无法识别
- 识别算法失效
- 置信度分数异常

**诊断步骤**：
1. 分析新验证码特征
2. 检查现有算法适用性
3. 对比历史验证码样本

**解决方案**：
```python
# 添加新的识别算法
# 在src/captcha/slider.py的find_gap_position函数中
# 添加新的检测方法

# 调整算法权重
method_priority = {
    "alpha_shape": 5.0,    # 原有算法
    "new_method": 3.0,      # 新增算法
    # ... 其他算法
}
```

**章节来源**
- [src/captcha/slider.py:987-996](file://src/captcha/slider.py#L987-L996)

### API服务问题

#### 端口占用
**症状表现**：
- 启动HTTP服务时抛出端口占用异常
- 服务无法正常启动
- 日志显示Address already in use

**诊断步骤**：
1. 检查端口占用情况
2. 查找占用进程
3. 验证防火墙设置

**解决方案**：
```bash
# 检查端口占用
netstat -ano | findstr :9998

# 更换端口号
# 在src/server/api.py中修改SERVER_PORT
SERVER_PORT = 9999  # 或其他可用端口

# 杀死占用进程
taskkill /PID <进程ID> /F
```

**章节来源**
- [src/server/api.py:16-17](file://src/server/api.py#L16-L17)

#### 连接超时
**症状表现**：
- API请求超时
- 响应时间过长
- 客户端收到超时错误

**诊断步骤**：
1. 检查网络连接
2. 分析服务器负载
3. 监控系统资源

**解决方案**：
```python
# 增加超时时间
# 在test_api.py中修改timeout参数
resp = urllib.request.urlopen(req, timeout=600)  # 从60增加到600

# 优化服务器性能
# 在src/server/api.py中调整线程池大小
# 使用更高效的并发处理
```

**章节来源**
- [test_api.py:21](file://test_api.py#L21)

### 系统兼容性问题

#### Windows/Linux差异
**症状表现**：
- 在不同操作系统上表现不一致
- Linux环境下headless模式问题
- 文件路径处理差异

**诊断步骤**：
1. 检查操作系统类型
2. 验证文件路径格式
3. 测试headless模式

**解决方案**：
```python
# 检测Linux桌面环境
import os
import platform

def detect_linux_desktop():
    if platform.system() == "Linux":
        display = os.environ.get("DISPLAY")
        return display is not None
    return False

# 根据环境调整配置
if detect_linux_desktop():
    # 启用headless模式
    options.add_argument("--headless=new")
else:
    # 启用正常模式
    options.add_argument("--start-maximized")
```

**章节来源**
- [src/browser/driver.py:28-38](file://src/browser/driver.py#L28-L38)

#### 权限问题
**症状表现**：
- 文件访问权限不足
- 驱动程序无法执行
- 目录创建失败

**诊断步骤**：
1. 检查文件权限
2. 验证目录所有权
3. 测试执行权限

**解决方案**：
```bash
# Windows权限设置
icacls "files/chrome/chrome.exe" /grant Users:F
icacls "files/chromedriver/chromedriver.exe" /grant Users:F

# Linux权限设置
chmod +x files/chrome/chrome.exe
chmod +x files/chromedriver/chromedriver.exe
chmod +x files/chrome-linux/google-chrome
chmod +x files/chromedriver-linux/chromedriver

# 设置目录权限
chmod -R 755 files/
```

**章节来源**
- [src/browser/driver.py:70-74](file://src/browser/driver.py#L70-L74)

### 性能问题排查

#### 查询响应慢
**症状表现**：
- 单次查询耗时过长
- 系统响应延迟
- 资源使用率过高

**诊断步骤**：
1. 分析日志时间戳
2. 监控系统资源
3. 识别性能瓶颈

**解决方案**：
```python
# 优化查询流程
# 减少不必要的等待时间
time.sleep(0.3)  # 从1.0减少到0.3

# 优化验证码处理
# 调整重试策略
max_retries = 3  # 从10减少到3

# 启用更多性能优化选项
options.add_argument("--disable-gpu")
options.add_argument("--disable-dev-shm-usage")
```

**章节来源**
- [src/browser/query.py:98-101](file://src/browser/query.py#L98-L101)

#### 内存泄漏问题
**症状表现**：
- 内存使用持续增长
- 系统性能下降
- 最终内存耗尽

**诊断步骤**：
1. 监控内存使用情况
2. 检查资源释放
3. 分析异常退出

**解决方案**：
```python
# 确保资源正确释放
def cleanup(signum=None, frame=None):
    global browser_driver
    if browser_driver:
        try:
            browser_driver.quit()
        except Exception as e:
            logger.warning(f"关闭浏览器时出错: {e}")
    os._exit(0)

# 注册信号处理器
signal.signal(signal.SIGINT, cleanup)
signal.signal(signal.SIGTERM, cleanup)
```

**章节来源**
- [main.py:243-260](file://main.py#L243-L260)

### 日志分析技巧

#### 错误代码解读
系统使用标准的HTTP状态码和自定义错误消息：

| 状态码 | 含义 | 可能原因 |
|--------|------|----------|
| 200 | 成功 | 查询成功，返回结果 |
| 400 | 请求错误 | cert_number参数为空或格式错误 |
| 404 | 路径不存在 | 请求了不存在的API路径 |
| 500 | 服务器错误 | 程序内部异常或依赖问题 |

#### 日志级别分析
- **DEBUG**：详细的操作步骤和中间结果
- **INFO**：关键操作和状态信息
- **WARNING**：潜在问题和警告信息
- **ERROR**：错误和异常情况

**章节来源**
- [src/server/api.py:90-106](file://src/server/api.py#L90-L106)

### 调试方法

#### 基础调试
```python
# 启用详细日志
import logging
logging.basicConfig(level=logging.DEBUG)

# 检查配置文件
import json
with open('files/config.json', 'r') as f:
    config = json.load(f)
    print(json.dumps(config, indent=2, ensure_ascii=False))
```

#### 验证码调试
```python
# 保存调试图片
back_img.save("logs/debug_back.png")
front_img.save("logs/debug_front.png")

# 检查算法输出
print(f"识别结果: gap_x={gap_x}, match_score={match_score}")
print(f"置信度: {cluster_confidence}")
```

**章节来源**
- [src/captcha/slider.py:1101-1102](file://src/captcha/slider.py#L1101-L1102)

## 结论
本项目通过模块化设计和多算法融合策略，实现了稳定的特种设备证书查询功能。系统在浏览器驱动管理、验证码识别处理和HTTP服务接口等方面都有完善的错误处理和性能优化机制。

针对常见的故障问题，本文提供了详细的诊断步骤、解决方案和预防措施。用户可以通过本文档提供的工具和方法，快速定位和解决大部分使用过程中遇到的问题。

建议定期更新Chrome和ChromeDriver版本，监控系统资源使用情况，并根据实际需求调整性能参数，以获得最佳的使用体验。

## 附录

### 常用命令
```bash
# 启动应用程序
python main.py

# 测试API接口
python test_api.py

# 检查端口占用
netstat -ano | findstr :9998

# 查看日志文件
dir logs\2026\*.log
```

### 配置文件示例
```json
{
    "app": {
        "name": "SpecialEqCertChecker",
        "version": "1.0.0"
    }
}
```

### API接口规范
- **基础URL**: http://localhost:9998
- **查询接口**: POST /query
- **健康检查**: GET /health
- **请求头**: Content-Type: application/json
- **响应格式**: JSON