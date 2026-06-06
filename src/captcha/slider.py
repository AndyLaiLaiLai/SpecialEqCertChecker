"""拼图验证码识别与滑块拖动模块。

负责处理拼图滑动验证码：
1. 等待验证码弹窗出现
2. 从 base64 图片中识别拼图缺口位置
3. 模拟人类行为拖动滑块到正确位置
"""

import base64
import io
import logging
import math
import random
import time

from PIL import Image
from selenium import webdriver
from selenium.webdriver import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from src.browser.query import QUERY_BUTTON_ID

logger = logging.getLogger(__name__)

# ===== CSS 选择器常量 =====
CAPTCHA_CONTAINER_SELECTOR = ".code-con"       # 验证码弹窗容器
CAPTCHA_BTN_SELECTOR = ".code-btn-m"            # 滑块按钮
CAPTCHA_BTN_TRACK_SELECTOR = ".code-btn"        # 滑块轨道
CAPTCHA_FRONT_IMG_SELECTOR = ".code-front-img"  # 拼图块图片
CAPTCHA_BACK_IMG_SELECTOR = ".code-back-img"    # 背景图

# ===== 图片尺寸常量（像素）=====
BACK_IMG_WIDTH = 500     # 背景图宽度
BACK_IMG_HEIGHT = 281    # 背景图高度
FRONT_IMG_WIDTH = 55     # 拼图块宽度
FRONT_IMG_HEIGHT = 45    # 拼图块高度


class CaptchaTimeoutError(Exception):
    """验证码图片超时异常：验证码弹窗在规定时间内未出现。"""
    pass


def wait_for_captcha(driver: webdriver.Chrome, max_retries: int = 20) -> bool:
    """等待验证码弹窗出现，期间每2秒点击一次查询按钮。

    每2秒点击一次查询按钮尝试触发验证码弹窗。
    当点击次数达到总数一半时（默认第10次），刷新页面重新尝试，
    之后再试剩余次数，总计最多 max_retries 次点击。

    Args:
        driver: Selenium WebDriver 实例。
        max_retries: 最大点击重试次数，默认20次。

    Returns:
        bool: 验证码是否成功出现。

    Raises:
        CaptchaTimeoutError: 当达到最大重试次数验证码仍未出现时抛出。
    """
    import time as time_module
    
    try:
        logger.info(f"等待验证码弹窗出现（最多点击{max_retries}次）...")
        start_time = time_module.time()
        last_click_time = 0
        click_count = 0
        refreshed = False  # 是否已经刷新过页面
        refresh_at = max_retries // 2  # 在第几次点击时刷新页面
        
        while click_count < max_retries:
            # 每2秒点击一次查询按钮
            if time_module.time() - last_click_time >= 2:
                click_count += 1
                
                # 达到一半次数时刷新页面重新尝试
                if click_count == refresh_at and not refreshed:
                    logger.info(f"已点击{click_count}次验证码未出现，刷新页面重试...")
                    try:
                        driver.refresh()
                        time_module.sleep(1)  # 等待页面重新加载
                    except Exception as e:
                        logger.warning(f"刷新页面失败: {e}")
                    refreshed = True
                    last_click_time = time_module.time()
                    continue
                
                try:
                    query_button = driver.find_element(By.ID, QUERY_BUTTON_ID)
                    driver.execute_script("arguments[0].click();", query_button)
                    logger.info(f"已点击查询按钮 (第{click_count}/{max_retries}次)")
                    last_click_time = time_module.time()
                except Exception as e:
                    logger.debug(f"点击查询按钮失败: {e}")
            
            # 尝试多种可能的选择器
            selectors = [
                (By.CSS_SELECTOR, CAPTCHA_CONTAINER_SELECTOR),
                (By.CSS_SELECTOR, ".code-btn-m"),
                (By.CSS_SELECTOR, ".code-front-img"),
                (By.CSS_SELECTOR, ".code-back-img"),
                (By.XPATH, "//*[contains(@class, 'code') and contains(@class, 'con')]"),
            ]
            
            for selector in selectors:
                try:
                    element = driver.find_element(*selector)
                    if element.is_displayed():
                        logger.info(f"验证码弹窗已出现 (匹配选择器: {selector})")
                        return True
                except Exception:
                    continue
            
            time_module.sleep(0.2)
        
        logger.error(f"点击{max_retries}次后验证码仍未出现")
        raise CaptchaTimeoutError("无法获取公示信息查询平台的验证码")
    except CaptchaTimeoutError:
        raise
    except Exception as e:
        logger.error(f"等待验证码弹窗时出错: {e}")
        raise CaptchaTimeoutError(f"无法获取公示信息查询平台的验证码")


def get_captcha_images(driver: webdriver.Chrome, max_retries: int = 3) -> tuple:
    """获取验证码的背景图和拼图块图片。

    使用显式等待确保图片元素已加载到 DOM 中，
    并加入 StaleElementReferenceException 重试机制。

    Args:
        driver: Selenium WebDriver 实例。
        max_retries: 元素失效时最多重试次数。

    Returns:
        tuple: (back_base64, front_base64) 两张图片的 base64 数据。
    """
    from selenium.common.exceptions import StaleElementReferenceException

    wait = WebDriverWait(driver, 5)
    for attempt in range(max_retries):
        try:
            # 等待验证码图片元素出现
            back_img = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, CAPTCHA_BACK_IMG_SELECTOR)))
            front_img = driver.find_element(By.CSS_SELECTOR, CAPTCHA_FRONT_IMG_SELECTOR)
            # 立即提取 base64 数据，避免元素过期
            back_base64 = get_base64_image_data(back_img)
            front_base64 = get_base64_image_data(front_img)
            if back_base64 and front_base64:
                logger.debug("成功获取验证码图片数据")
                return back_base64, front_base64
        except StaleElementReferenceException:
            logger.debug(f"图片元素已过期，第 {attempt + 1}/{max_retries} 次重试...")
            time.sleep(0.3)
            continue
    logger.warning("获取验证码图片数据失败，已重试多次")
    return "", ""


def get_base64_image_data(img_element) -> str:
    """从 img 元素获取 base64 图片数据。

    Args:
        img_element: Selenium WebElement 实例。

    Returns:
        str: base64 编码的图片数据（不含前缀）。
    """
    src = img_element.get_attribute("src") or ""
    if src.startswith("data:image"):
        prefix_end = src.find(",")
        if prefix_end != -1:
            return src[prefix_end + 1:]
    return ""


def base64_to_image(base64_data: str, keep_alpha: bool = False) -> Image.Image:
    """将 base64 数据转换为 PIL Image 对象。

    Args:
        base64_data: base64 编码的图片数据。
        keep_alpha: 是否保留Alpha通道（拼图块需要保留以获取形状信息）。

    Returns:
        Image.Image: PIL 图片对象。
    """
    image_bytes = base64.b64decode(base64_data)
    img = Image.open(io.BytesIO(image_bytes))
    if keep_alpha and img.mode == 'RGBA':
        return img
    return img.convert("RGB")


def find_gap_position(back_img: Image.Image, front_img: Image.Image = None) -> tuple:
    """在背景图中找到拼图缺口的位置。

    缺口特征：正方形（约55x45），顶部有半圆缺失，右侧有半圆凸出。
    用户定义的坐标：在500px宽的图中，从最左侧到正方形缺口中间的像素值。

    策略优先级：
    1. Alpha通道形状匹配（多参数组合）
    2. Alpha通道边界覆盖率匹配
    3. 拼图块内容在背景中的反向定位
    4. 局部对比度检测（亮度+对比度综合）
    5. 灰色遮罩检测

    Args:
        back_img: 背景图（500x281）。
        front_img: 拼图块图片（可能包含Alpha通道）。

    Returns:
        tuple: (gap_x, match_score) 缺口中心X坐标和置信度分数。
    """
    import cv2
    import numpy as np
    import os

    os.makedirs("logs", exist_ok=True)

    back_width, back_height = back_img.size
    piece_w, piece_h = front_img.size if front_img else (FRONT_IMG_WIDTH, FRONT_IMG_HEIGHT)

    back_np = np.array(back_img)
    if back_np.ndim == 2:
        back_gray = back_np.copy()
    elif back_np.shape[2] == 4:
        back_gray = cv2.cvtColor(back_np[:, :, :3], cv2.COLOR_RGB2GRAY)
    else:
        back_gray = cv2.cvtColor(back_np, cv2.COLOR_RGB2GRAY)

    has_alpha = front_img is not None and front_img.mode == 'RGBA'
    logger.debug(f"拼图块模式: {front_img.mode if front_img else 'N/A'}, 有Alpha通道: {has_alpha}")
    logger.debug(f"拼图块尺寸: {piece_w}x{piece_h}, 背景尺寸: {back_width}x{back_height}")

    candidates = []

    # ===== 方法1: Alpha通道形状匹配（多参数组合）=====
    if has_alpha:
        front_np = np.array(front_img)
        alpha = front_np[:, :, 3]
        piece_mask = (alpha > 10).astype(np.uint8) * 255

        logger.debug(f"Alpha通道: 非透明像素={np.sum(alpha > 10)}, 透明像素={np.sum(alpha <= 10)}")

        kernel3 = np.ones((3, 3), np.uint8)
        kernel5 = np.ones((5, 5), np.uint8)

        # 拼图块边界提取方法：使用多种形态学操作获取不同粗细的边界
        # 为什么用多种方法：单一方法可能对某些背景图失效（如暗色/高对比度场景），
        # 多种方法产生多个候选结果，后续通过投票聚类消除单方法的假阳性
        boundary_methods = {
            "dilate1": lambda m: cv2.absdiff(cv2.dilate(m, kernel3, iterations=1), m),  # 1次膨胀边界（细）
            "dilate2": lambda m: cv2.absdiff(cv2.dilate(m, kernel3, iterations=2), m),  # 2次膨胀边界（粗）
            "erode1": lambda m: cv2.absdiff(m, cv2.erode(m, kernel3, iterations=1)),    # 1次腐蚀边界
            "morph_grad": lambda m: cv2.morphologyEx(m, cv2.MORPH_GRADIENT, kernel3),    # 形态学梯度（3x3）
            "morph_grad5": lambda m: cv2.morphologyEx(m, cv2.MORPH_GRADIENT, kernel5),   # 形态学梯度（5x5，更粗）
            "canny": lambda m: cv2.Canny(m, 50, 150),                                   # Canny边缘
            "sobel": lambda m: cv2.addWeighted(                                         # Sobel梯度（XY方向融合）
                cv2.convertScaleAbs(cv2.Sobel(m, cv2.CV_16S, 1, 0, ksize=3)), 0.5,
                cv2.convertScaleAbs(cv2.Sobel(m, cv2.CV_16S, 0, 1, ksize=3)), 0.5, 0
            ),
        }

        # Canny边缘检测多参数组合：不同阈值对不同对比度的背景图效果不同
        # 低阈值(30,80)：敏感，能检测弱边缘但噪音多
        # 高阈值(100,250)：只检测强边缘，可能漏检
        # 7种边界方法 × 4种Canny参数 = 最多28个候选，投票后取共识最高的位置
        canny_params = [(30, 80), (50, 150), (80, 200), (100, 250)]

        alpha_all_results = []

        for bname, bfunc in boundary_methods.items():
            piece_boundary = bfunc(piece_mask)
            if np.sum(piece_boundary) == 0:
                continue

            for low, high in canny_params:
                back_edges = cv2.Canny(back_gray, low, high)
                result = cv2.matchTemplate(back_edges, piece_boundary, cv2.TM_CCOEFF_NORMED)
                min_val, max_val, min_loc, max_loc = cv2.minMaxLoc(result)

                gap_x = max_loc[0] + piece_w // 2

                # 边界过滤：排除图片边缘的假阳性
                if gap_x < piece_w or gap_x > back_width - piece_w:
                    logger.debug(f"Alpha匹配[{bname},Canny({low},{high})]: X={gap_x} (边界区域，跳过)")
                    continue

                logger.debug(f"Alpha匹配[{bname},Canny({low},{high})]: X={gap_x}, 匹配度={max_val:.4f}")
                alpha_all_results.append((gap_x, max_val))

        # 投票聚类：将位置相近（±20px）的候选归为一簇，取票数最多的簇
        # 容差20px原因：拼图块宽55px，中心偏移20px仍在块内，算同一缺口位置
        if alpha_all_results:
            vote_tolerance = 20
            vote_clusters = []
            used = [False] * len(alpha_all_results)

            for i, (x1, s1) in enumerate(alpha_all_results):
                if used[i]:
                    continue
                cluster = [(x1, s1)]
                used[i] = True
                for j, (x2, s2) in enumerate(alpha_all_results):
                    if used[j] or i == j:
                        continue
                    if abs(x2 - x1) <= vote_tolerance:
                        cluster.append((x2, s2))
                        used[j] = True
                vote_clusters.append(cluster)

            best_vote_cluster = max(vote_clusters, key=lambda c: len(c))
            vote_x = int(np.mean([x for x, s in best_vote_cluster]))
            vote_count = len(best_vote_cluster)
            vote_best_score = max(s for x, s in best_vote_cluster)
            vote_confidence = vote_count / len(alpha_all_results)

            logger.info(f"Alpha投票: X={vote_x}, 票数={vote_count}/{len(alpha_all_results)}, "
                        f"置信度={vote_confidence:.2f}, 最高分={vote_best_score:.4f}")

            for cx, cs in best_vote_cluster:
                logger.debug(f"  投票成员: X={cx}, 分数={cs:.4f}")

            # 置信度阈值0.2：至少20%的候选落在同一簇，才认为该位置可信
            # 低于0.2说明结果极度分散，所有候选可能都是噪音
            if vote_confidence > 0.2:
                # 使用sqrt缩放：票数分散时不过度惩罚（如9/28票，sqrt(0.32)=0.57 vs 线性0.32）
                # 原因：28个候选中9票已是较好结果，线性缩放会过度压低分数
                sqrt_conf = math.sqrt(vote_confidence)
                candidates.append((vote_x, vote_best_score * sqrt_conf, "alpha_shape"))
                logger.debug(f"  alpha_shape分数: {vote_best_score:.4f} * sqrt({vote_confidence:.2f})={sqrt_conf:.3f} = {vote_best_score * sqrt_conf:.4f}")

                # 当主簇票数不够压倒性时，也提交第二大簇作为备选
                if vote_confidence < 0.6 and len(vote_clusters) >= 2:
                    sorted_clusters = sorted(vote_clusters, key=lambda c: len(c), reverse=True)
                    second_cluster = sorted_clusters[1]
                    second_x = int(np.mean([x for x, s in second_cluster]))
                    second_count = len(second_cluster)
                    second_best = max(s for x, s in second_cluster)
                    second_conf = second_count / len(alpha_all_results)
                    second_sqrt = math.sqrt(second_conf)
                    candidates.append((second_x, second_best * second_sqrt, "alpha_shape"))
                    logger.debug(f"  alpha_shape备选簇: X={second_x}, 票数={second_count}/{len(alpha_all_results)}, 分数={second_best * second_sqrt:.4f}")

    # ===== 方法2: 拼图块高频纹理匹配（Laplacian滤波后） =====
    # 原始RGB内容匹配不可靠：缺口区域常被阴影/暗化处理，导致真实位置匹配分低，
    # 而图片中其他区域"碰巧"匹配得更高分。改用Laplacian高通滤波后匹配，
    # 只关注纹理/边缘，忽略亮度差异。
    if front_img is not None:
        front_np = np.array(front_img)
        if front_np.ndim == 3 and front_np.shape[2] == 4:
            front_rgb = front_np[:, :, :3]
        else:
            front_rgb = front_np
        front_gray = cv2.cvtColor(front_rgb, cv2.COLOR_RGB2GRAY)

        if has_alpha:
            alpha = np.array(front_img)[:, :, 3]
            piece_mask_f = (alpha > 10).astype(np.uint8) * 255
        else:
            piece_mask_f = np.ones((piece_h, piece_w), dtype=np.uint8) * 255

        # Laplacian高通滤波：去除亮度差异，只保留纹理/边缘
        front_hp = cv2.Laplacian(front_gray, cv2.CV_64F, ksize=3)
        back_hp = cv2.Laplacian(back_gray, cv2.CV_64F, ksize=3)

        # 转回uint8用于模板匹配
        front_hp_u8 = cv2.convertScaleAbs(front_hp)
        back_hp_u8 = cv2.convertScaleAbs(back_hp)

        # 遮罩处理：拼图块外部填充均值
        mean_val = np.mean(front_hp_u8[piece_mask_f > 0]) if np.sum(piece_mask_f > 0) > 0 else 128
        template_hp = front_hp_u8.copy()
        template_hp[piece_mask_f == 0] = int(mean_val)

        result = cv2.matchTemplate(back_hp_u8, template_hp, cv2.TM_CCOEFF_NORMED)
        min_val, max_val, min_loc, max_loc = cv2.minMaxLoc(result)
        gap_x = max_loc[0] + piece_w // 2
        logger.info(f"Laplacian匹配: X={gap_x}, 匹配度={max_val:.4f}")
        if max_val > 0.15 and piece_w < gap_x < back_width - piece_w:
            candidates.append((gap_x, max_val * 0.8, "laplacian_match"))

        # ===== 方法2b: Canny边缘模板匹配（投票机制） =====
        canny_all_results = []

        for low, high in [(30, 80), (50, 150), (80, 200), (100, 250)]:
            back_edges = cv2.Canny(back_gray, low, high)
            front_edges = cv2.Canny(front_gray, low, high)

            if np.sum(front_edges) == 0:
                continue

            result = cv2.matchTemplate(back_edges, front_edges, cv2.TM_CCOEFF_NORMED)
            min_val, max_val, min_loc, max_loc = cv2.minMaxLoc(result)

            gap_x = max_loc[0] + piece_w // 2

            if gap_x < piece_w or gap_x > back_width - piece_w:
                logger.debug(f"Canny边缘匹配({low},{high}): X={gap_x} (边界区域，跳过)")
                continue

            logger.debug(f"Canny边缘匹配({low},{high}): X={gap_x}, 匹配度={max_val:.4f}")
            canny_all_results.append((gap_x, max_val))

        if canny_all_results and len(canny_all_results) >= 2:
            vote_tolerance = 20
            vote_clusters = []
            used = [False] * len(canny_all_results)

            for i, (x1, s1) in enumerate(canny_all_results):
                if used[i]:
                    continue
                cluster = [(x1, s1)]
                used[i] = True
                for j, (x2, s2) in enumerate(canny_all_results):
                    if used[j] or i == j:
                        continue
                    if abs(x2 - x1) <= vote_tolerance:
                        cluster.append((x2, s2))
                        used[j] = True
                vote_clusters.append(cluster)

            best_vote_cluster = max(vote_clusters, key=lambda c: len(c))
            vote_x = int(np.mean([x for x, s in best_vote_cluster]))
            vote_count = len(best_vote_cluster)
            vote_best_score = max(s for x, s in best_vote_cluster)
            vote_confidence = vote_count / len(canny_all_results)

            logger.debug(f"Canny投票: X={vote_x}, 票数={vote_count}/{len(canny_all_results)}, "
                        f"置信度={vote_confidence:.2f}, 最高分={vote_best_score:.4f}")

            if vote_confidence > 0.3:
                canny_sqrt_conf = math.sqrt(vote_confidence)
                candidates.append((vote_x, vote_best_score * canny_sqrt_conf, "canny_edge"))
            elif len(canny_all_results) >= 2:
                # 投票分散但有个别高分结果，保留最佳单结果（降低分数）
                best_single = max(canny_all_results, key=lambda r: r[1])
                candidates.append((best_single[0], best_single[1] * 0.5, "canny_edge"))

        # ===== 方法2c: 颜色直方图匹配（HSV空间，对暗色区域更有效） =====
        back_np = np.array(back_img)
        front_hsv = cv2.cvtColor(front_rgb, cv2.COLOR_RGB2HSV)
        back_hsv = cv2.cvtColor(back_np, cv2.COLOR_RGB2HSV)
        alpha_mask = (alpha > 10).astype(np.uint8) if has_alpha else np.ones((piece_h, piece_w), dtype=np.uint8)

        # 拼图块HSV直方图（只看alpha>0的像素）
        hist_ranges = (0, 180, 0, 256)
        hist_bins = (30, 32)
        piece_hist = cv2.calcHist([front_hsv], [0, 1], alpha_mask, hist_bins, hist_ranges)
        cv2.normalize(piece_hist, piece_hist, 0, 1, cv2.NORM_MINMAX)

        best_hist_score = 0
        best_hist_x = 0
        for x_try in range(piece_w, back_width - piece_w, 5):
            # 尝试多个y位置
            for y_try in range(10, back_height - piece_h - 10, 12):
                region = back_hsv[y_try:y_try + piece_h, x_try:x_try + piece_w]
                region_hist = cv2.calcHist([region], [0, 1], alpha_mask, hist_bins, hist_ranges)
                cv2.normalize(region_hist, region_hist, 0, 1, cv2.NORM_MINMAX)
                # 相关性比较: 1=完美匹配, 0=不相关
                corr = cv2.compareHist(piece_hist, region_hist, cv2.HISTCMP_CORREL)
                if corr > best_hist_score:
                    best_hist_score = corr
                    best_hist_x = x_try + piece_w // 2

        logger.info(f"直方图匹配: X={best_hist_x}, 匹配度={best_hist_score:.4f}")
        if best_hist_score > 0.5 and piece_w < best_hist_x < back_width - piece_w:
            # 高分直方图匹配非常可靠，使用动态权重：分数越高权重越大
            hist_weight = 0.5 + best_hist_score * 0.3  # 0.97 -> 0.79, 0.80 -> 0.74, 0.60 -> 0.68
            candidates.append((best_hist_x, best_hist_score * hist_weight, "color_hist"))

    # ===== 方法3: 局部对比度检测（亮度差异 + 对比度差异综合）=====
    # 原理：缺口区域被灰色遮罩覆盖，与周围正常图片相比亮度偏低、内部纹理较平坦
    # 三个维度综合评分：亮度差异(0.5) + 对比度差异(0.3) + 内部平坦度(0.2)
    best_contrast_score = 0
    best_contrast_x = back_width // 2
    best_contrast_detail = ""

    # 扫描步长6px：平衡精度和速度，拼图块宽55px，步长6px不会错过缺口
    step = 6
    for x in range(piece_w, back_width - piece_w * 2, step):
        for y in range(20, back_height - piece_h - 20, step):
            region = back_gray[y:y + piece_h, x:x + piece_w]
            region_mean = region.mean()
            region_std = region.std()

            # 周围区域采样边距：取缺口周围8px宽的环形区域作为参考基准
            margin = 8
            surround_values = []
            surround_std_values = []

            top = back_gray[max(0, y - margin):y, x:x + piece_w]
            if top.size > 0:
                surround_values.append(top.mean())
                surround_std_values.append(top.std())

            bottom = back_gray[y + piece_h:min(back_height, y + piece_h + margin), x:x + piece_w]
            if bottom.size > 0:
                surround_values.append(bottom.mean())
                surround_std_values.append(bottom.std())

            left = back_gray[y:y + piece_h, max(0, x - margin):x]
            if left.size > 0:
                surround_values.append(left.mean())
                surround_std_values.append(left.std())

            right = back_gray[y:y + piece_h, x + piece_w:min(back_width, x + piece_w + margin)]
            if right.size > 0:
                surround_values.append(right.mean())
                surround_std_values.append(right.std())

            if not surround_values:
                continue

            surround_mean = np.mean(surround_values)
            surround_std_avg = np.mean(surround_std_values)

            # 排除接近纯黑的区域（图片暗角/边缘，不是缺口）
            if region_mean < 15:
                continue

            brightness_diff = abs(region_mean - surround_mean) / (surround_mean + 1e-6)

            contrast_diff = abs(region_std - surround_std_avg) / (surround_std_avg + 1e-6)

            if region_mean < 15 and surround_mean > 40:
                brightness_diff *= 0.5

            score = brightness_diff * 0.5 + contrast_diff * 0.3 + (1.0 - min(region_std / 80.0, 1.0)) * 0.2

            # 关键修正：缺口区域内部对比度应低于周围（缺口是平坦的暗色区域）
            # 如果区域内部纹理比周围更复杂，说明是图片自然特征而非缺口
            if region_std > surround_std_avg * 1.5 and region_mean > surround_mean:
                score *= 0.05  # 强力惩罚：亮且高纹理的区域
            elif region_std > surround_std_avg * 1.2:
                score *= 0.3  # 中等惩罚：纹理明显多于周围
            elif region_std > surround_std_avg and region_mean > 180:
                score *= 0.4  # 亮区域内部对比度偏高时降分

            if score > best_contrast_score:
                best_contrast_score = score
                best_contrast_x = x + piece_w // 2
                best_contrast_detail = f"mean={region_mean:.1f}, surround={surround_mean:.1f}, std={region_std:.1f}, s_std={surround_std_avg:.1f}"

    logger.info(f"局部对比度: X={best_contrast_x}, 得分={best_contrast_score:.4f} ({best_contrast_detail})")
    if best_contrast_score > 0.3:
        candidates.append((best_contrast_x, best_contrast_score, "local_contrast"))

    # ===== 方法3b: 缺口阴影检测（自适应阈值 + 形态学）=====
    # 原理：缺口区域因灰色遮罩覆盖，在自适应阈值二值化后呈现为白色（暗区域反转为白）
    # 使用多个block_size是因为不同背景亮度下，自适应阈值的敏感度不同
    try:
        # 缺口通常比周围暗，用自适应阈值找出暗区域
        blur = cv2.GaussianBlur(back_gray, (11, 11), 0)
        
        best_shadow_x = None
        best_shadow_score = 0
        
        # 尝试多个阈值找出缺口阴影
        # 多尺度block_size：21(细粒度)到 61(粗粒度)，确保至少一个能检测到缺口
        for block_size in [21, 31, 41, 51, 61]:
            adaptive = cv2.adaptiveThreshold(blur, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                            cv2.THRESH_BINARY_INV, block_size, 5)
            kernel7 = np.ones((7, 7), np.uint8)
            cleaned = cv2.morphologyEx(adaptive, cv2.MORPH_CLOSE, kernel7, iterations=2)
            cleaned = cv2.morphologyEx(cleaned, cv2.MORPH_OPEN, kernel7, iterations=1)
            
            # 连通域筛选：缺口面积约55×45=2475px，允许范围150~5000px
            # 下限150：排除噪点；上限5000：排除大面积暗角/黑边
            contours, _ = cv2.findContours(cleaned, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            
            for contour in contours:
                cx, cy, w, h = cv2.boundingRect(contour)
                area = cv2.contourArea(contour)
                
                if area < 200 or w < 15 or h < 15:
                    continue
                if w > piece_w * 4 or h > piece_h * 4:
                    continue
                    
                center_x = cx + w // 2
                center_y = cy + h // 2
                
                if center_x < piece_w or center_x > back_width - piece_w:
                    continue
                if center_y < back_height * 0.05 or center_y > back_height * 0.95:
                    continue
                
                # 计算与拼图块尺寸的匹配度
                size_ratio = (w * h) / (piece_w * piece_h) if piece_w * piece_h > 0 else 0
                if size_ratio < 0.2 or size_ratio > 5.0:
                    continue
                
                size_score = max(0, 1.0 - abs(1.0 - size_ratio))
                fill_ratio = area / (w * h) if w * h > 0 else 0
                aspect = w / h if h > 0 else 999
                expected_aspect = piece_w / piece_h
                aspect_score = max(0, 1.0 - abs(aspect - expected_aspect) / 1.5)
                y_score = 1.0 - abs(center_y - back_height / 2) / (back_height / 2)
                
                total = size_score * 0.35 + aspect_score * 0.35 + fill_ratio * 0.15 + y_score * 0.15
                
                if total > best_shadow_score:
                    best_shadow_score = total
                    best_shadow_x = center_x
        
        if best_shadow_x is not None and best_shadow_score > 0.2:
            logger.info(f"阴影检测: X={best_shadow_x}, 得分={best_shadow_score:.4f}")
            candidates.append((best_shadow_x, best_shadow_score * 0.9, "shadow_detect"))
    except Exception as e:
        logger.debug(f"阴影检测异常: {e}")

    # ===== 方法4: 灰色遮罩检测 =====
    # 原理：缺口区域被半透明灰色遮罩覆盖，RGB三通道差值很小（接近灰色）
    # 通过查找"RGB三通道差值<阈值"的像素块来定位缺口
    if back_np.ndim == 3 and back_np.shape[2] >= 3:
        if back_np.shape[2] == 4:
            rgb_np = back_np[:, :, :3]
        else:
            rgb_np = back_np

        r_ch = rgb_np[:, :, 0].astype(int)
        g_ch = rgb_np[:, :, 1].astype(int)
        b_ch = rgb_np[:, :, 2].astype(int)

        rg_diff = np.abs(r_ch - g_ch)
        rb_diff = np.abs(r_ch - b_ch)
        gb_diff = np.abs(g_ch - b_ch)

        best_gray_x = None
        best_gray_conf = 0

        # 多阈值扫描：不同背景图下灰色程度不同
        # 阈值8: 严格灰色（只检测完全灰色的区域）
        # 阈值20: 宽松灰色（检测偏灰色的区域，但可能假阳性）
        for gray_threshold in [8, 12, 15, 20]:
            gray_mask = (rg_diff < gray_threshold) & (rb_diff < gray_threshold) & (gb_diff < gray_threshold)
            gray_mask_uint8 = gray_mask.astype(np.uint8) * 255

            gray_pixel_count = np.sum(gray_mask)
            total_pixels = back_width * back_height
            gray_ratio = gray_pixel_count / total_pixels

            if gray_ratio < 0.005 or gray_ratio > 0.4:
                continue

            kernel5 = np.ones((5, 5), np.uint8)
            dilated_mask = cv2.dilate(gray_mask_uint8, kernel5, iterations=2)
            eroded_mask = cv2.erode(dilated_mask, kernel5, iterations=1)

            contours, _ = cv2.findContours(eroded_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

            expected_ratio = piece_w / piece_h

            for contour in contours:
                cx, cy, w, h = cv2.boundingRect(contour)
                contour_area = cv2.contourArea(contour)

                aspect_ratio = w / h if h > 0 else 999
                if aspect_ratio < 0.7 or aspect_ratio > 2.5:
                    continue
                if h < 25:
                    continue

                # 排除覆盖整个图片的区域（不是缺口）
                if w > back_width * 0.5 and h > back_height * 0.5:
                    continue

                contour_center_y = cy + h // 2
                if contour_center_y < back_height * 0.1 or contour_center_y > back_height * 0.9:
                    continue

                contour_center_x = cx + w // 2
                if contour_center_x < piece_w or contour_center_x > back_width - piece_w:
                    continue

                if contour_area < 300:
                    continue

                rect_area = w * h
                fill_ratio = contour_area / rect_area if rect_area > 0 else 0

                size_diff = abs(w - piece_w) + abs(h - piece_h)
                size_score = max(0, 1.0 - size_diff / 60.0)

                ratio_diff = abs(aspect_ratio - expected_ratio)
                ratio_score = max(0, 1.0 - ratio_diff / 1.0)

                y_center_score = 1.0 - abs(contour_center_y - back_height / 2) / (back_height / 2)

                total_score = size_score * 0.3 + ratio_score * 0.4 + fill_ratio * 0.15 + y_center_score * 0.15

                if total_score > best_gray_conf:
                    best_gray_conf = total_score
                    best_gray_x = contour_center_x
                    logger.debug(f"灰色检测(阈值{gray_threshold}): 位置({cx},{cy}), 大小{w}x{h}, 宽高比={aspect_ratio:.2f}, 得分={total_score:.4f}")

        if best_gray_x is not None and best_gray_conf > 0.3:
            logger.info(f"灰色遮罩检测: X={best_gray_x}, 置信度={best_gray_conf:.4f}")
            candidates.append((best_gray_x, best_gray_conf, "gray_mask"))

    # ===== 方法5: 缺口暗度检测（alpha遮罩滑动检测背景暗区） =====
    # 核心原理：缺口区域被阴影/暗化处理，用alpha遮罩在每个位置检查
    # 背景在拼图块区域内是否比周围更暗
    if has_alpha:
        try:
            alpha = np.array(front_img)[:, :, 3]
            gap_piece_mask = (alpha > 10).astype(np.uint8)  # 0 or 1
            mask_count = np.sum(gap_piece_mask)

            best_dark_x = None
            best_dark_score = 0

            # 使用RGB的亮度而非灰度，因为背景图转RGB后更准确
            if back_np.ndim == 3:
                bright_img = np.mean(back_np[:, :, :3].astype(float), axis=2)
            else:
                bright_img = back_np.astype(float)

            margin = 6  # 周围区域边距
            # 粗扫：大步长快速定位最佳区域
            coarse_best_x = None
            coarse_best_score = 0
            for y_try in range(10, back_height - piece_h - 10, 12):
                for x_try in range(piece_w, back_width - piece_w, 8):
                    region = bright_img[y_try:y_try + piece_h, x_try:x_try + piece_w]
                    if region.shape != gap_piece_mask.shape:
                        continue
                    inner_vals = region[gap_piece_mask > 0]
                    if len(inner_vals) == 0:
                        continue
                    inner_mean = np.mean(inner_vals)
                    if inner_mean < 10:
                        continue

                    y1 = max(0, y_try - margin)
                    y2 = min(back_height, y_try + piece_h + margin)
                    x1 = max(0, x_try - margin)
                    x2 = min(back_width, x_try + piece_w + margin)
                    surround = bright_img[y1:y2, x1:x2]
                    sy = y_try - y1
                    sx = x_try - x1
                    sur_mask = np.ones(surround.shape, dtype=bool)
                    if sy >= 0 and sy + piece_h <= surround.shape[0] and sx >= 0 and sx + piece_w <= surround.shape[1]:
                        sur_mask[sy:sy + piece_h, sx:sx + piece_w] = False
                    outer_vals = surround[sur_mask]
                    if len(outer_vals) == 0:
                        continue
                    outer_mean = np.mean(outer_vals)
                    darkness_diff = outer_mean - inner_mean
                    if darkness_diff <= 2:
                        continue

                    inner_std = np.std(inner_vals) if len(inner_vals) > 1 else 0
                    outer_std = np.std(outer_vals) if len(outer_vals) > 1 else 0
                    dark_score = min(darkness_diff / 50.0, 1.0)
                    if darkness_diff > 35:
                        dark_score *= 0.4
                    elif darkness_diff > 25:
                        dark_score *= 0.7
                    flat_bonus = max(0, 1.0 - inner_std / 25.0) * 0.15
                    if inner_std > outer_std * 1.3:
                        dark_score *= 0.3
                    elif inner_std > outer_std:
                        dark_score *= 0.6
                    total_dark = min(dark_score + flat_bonus, 0.8)
                    if total_dark > coarse_best_score:
                        coarse_best_score = total_dark
                        coarse_best_x = x_try

            # 精扫：在粗扫最佳位置±20px范围内，步长2px细化搜索
            if coarse_best_x is not None:
                refine_x1 = max(piece_w, coarse_best_x - 20)
                refine_x2 = min(back_width - piece_w, coarse_best_x + 20)
                for y_try in range(10, back_height - piece_h - 10, 4):
                    for x_try in range(refine_x1, refine_x2, 2):
                        region = bright_img[y_try:y_try + piece_h, x_try:x_try + piece_w]
                        if region.shape != gap_piece_mask.shape:
                            continue
                        inner_vals = region[gap_piece_mask > 0]
                        if len(inner_vals) == 0:
                            continue
                        inner_mean = np.mean(inner_vals)
                        if inner_mean < 10:
                            continue
                        y1 = max(0, y_try - margin)
                        y2 = min(back_height, y_try + piece_h + margin)
                        x1 = max(0, x_try - margin)
                        x2 = min(back_width, x_try + piece_w + margin)
                        surround = bright_img[y1:y2, x1:x2]
                        sy = y_try - y1
                        sx = x_try - x1
                        sur_mask = np.ones(surround.shape, dtype=bool)
                        if sy >= 0 and sy + piece_h <= surround.shape[0] and sx >= 0 and sx + piece_w <= surround.shape[1]:
                            sur_mask[sy:sy + piece_h, sx:sx + piece_w] = False
                        outer_vals = surround[sur_mask]
                        if len(outer_vals) == 0:
                            continue
                        outer_mean = np.mean(outer_vals)
                        darkness_diff = outer_mean - inner_mean
                        if darkness_diff <= 2:
                            continue
                        inner_std = np.std(inner_vals) if len(inner_vals) > 1 else 0
                        outer_std = np.std(outer_vals) if len(outer_vals) > 1 else 0
                        dark_score = min(darkness_diff / 50.0, 1.0)
                        if darkness_diff > 35:
                            dark_score *= 0.4
                        elif darkness_diff > 25:
                            dark_score *= 0.7
                        flat_bonus = max(0, 1.0 - inner_std / 25.0) * 0.15
                        if inner_std > outer_std * 1.3:
                            dark_score *= 0.3
                        elif inner_std > outer_std:
                            dark_score *= 0.6
                        total_dark = min(dark_score + flat_bonus, 0.8)
                        if total_dark > best_dark_score:
                            best_dark_score = total_dark
                            best_dark_x = x_try + piece_w // 2

            if best_dark_x is not None and best_dark_score > 0.2:
                logger.info(f"暗度检测: X={best_dark_x}, 得分={best_dark_score:.4f}")
                candidates.append((best_dark_x, best_dark_score, "gap_darkness"))
        except Exception as e:
            logger.debug(f"暗度检测异常: {e}")

    # ===== 方法5b: 纹理均匀度检测（缺口内部比周围更平坦）=====
    # 原理：缺口被灰色遮罩覆盖后内部纹理很平坦（std低），周围正常图片纹理复杂（std高）
    # 通过 inner_std/outer_std 比值定位缺口，比值越低说明越可能是缺口
    if has_alpha and front_img is not None:
        try:
            if back_np.ndim == 3:
                bright_tex = np.mean(back_np[:, :, :3].astype(float), axis=2)
            else:
                bright_tex = back_np.astype(float)

            best_uniform_score = 0
            best_uniform_x = None

            # 粗扫：步长8px全局扫描，用uniform_ratio=inner_std/outer_std定位最平坦区域
            coarse_best_x = None
            coarse_best_score = 0
            for y_try in range(10, back_height - piece_h - 10, 12):
                for x_try in range(piece_w, back_width - piece_w, 8):
                    region = bright_tex[y_try:y_try + piece_h, x_try:x_try + piece_w]
                    inner_std = np.std(region)
                    if inner_std < 1:
                        continue
                    y1 = max(0, y_try - 10)
                    y2 = min(back_height, y_try + piece_h + 10)
                    x1 = max(0, x_try - 20)
                    x2 = min(back_width, x_try + piece_w + 20)
                    left_region = bright_tex[y1:y2, x1:x_try]
                    right_region = bright_tex[y1:y2, x_try + piece_w:x2]
                    outer_vals = np.concatenate([left_region.flatten(), right_region.flatten()])
                    outer_std = np.std(outer_vals) if len(outer_vals) > 1 else 0
                    if outer_std < 1:
                        continue
                    uniform_ratio = inner_std / outer_std
                    if uniform_ratio >= 0.95:
                        continue
                    inner_mean = np.mean(region)
                    if inner_mean < 15:
                        continue
                    outer_mean = np.mean(outer_vals) if len(outer_vals) > 0 else inner_mean
                    if inner_mean > outer_mean + 5:
                        continue
                    u_score = min((1.0 - uniform_ratio) * 5.0, 1.0)
                    abs_flat_bonus = max(0, 1.0 - inner_std / 40.0) * 0.3
                    u_score = min(u_score + abs_flat_bonus, 0.6)
                    if u_score > coarse_best_score:
                        coarse_best_score = u_score
                        coarse_best_x = x_try

            # 精扫：在粗扫最佳位置±20px范围内，步长2px细化搜索
            # ±20px原因：粗扫步长8px，最大误差为8px，20px给足余量
            if coarse_best_x is not None:
                refine_x1 = max(piece_w, coarse_best_x - 20)
                refine_x2 = min(back_width - piece_w, coarse_best_x + 20)
                for y_try in range(10, back_height - piece_h - 10, 4):
                    for x_try in range(refine_x1, refine_x2, 2):
                        region = bright_tex[y_try:y_try + piece_h, x_try:x_try + piece_w]
                        inner_std = np.std(region)
                        y1 = max(0, y_try - 10)
                        y2 = min(back_height, y_try + piece_h + 10)
                        x1 = max(0, x_try - 20)
                        x2 = min(back_width, x_try + piece_w + 20)
                        left_region = bright_tex[y1:y2, x1:x_try]
                        right_region = bright_tex[y1:y2, x_try + piece_w:x2]
                        outer_vals = np.concatenate([left_region.flatten(), right_region.flatten()])
                        outer_std = np.std(outer_vals) if len(outer_vals) > 1 else 0
                        if outer_std < 1 or inner_std < 1:
                            continue
                        uniform_ratio = inner_std / outer_std
                        if uniform_ratio >= 0.95:
                            continue
                        inner_mean = np.mean(region)
                        if inner_mean < 15:
                            continue
                        outer_mean = np.mean(outer_vals) if len(outer_vals) > 0 else inner_mean
                        if inner_mean > outer_mean + 5:
                            continue
                        u_score = min((1.0 - uniform_ratio) * 5.0, 1.0)
                        abs_flat_bonus = max(0, 1.0 - inner_std / 40.0) * 0.3
                        u_score = min(u_score + abs_flat_bonus, 0.6)
                        if u_score > best_uniform_score:
                            best_uniform_score = u_score
                            best_uniform_x = x_try + piece_w // 2

            if best_uniform_x is not None and best_uniform_score > 0.15:
                logger.info(f"均匀度检测: X={best_uniform_x}, 得分={best_uniform_score:.4f}")
                candidates.append((best_uniform_x, best_uniform_score, "texture_uniform"))
        except Exception as e:
            logger.debug(f"均匀度检测异常: {e}")

    # ===== 方法6: alpha_shape位置验证 =====
    # 多维度验证: 暗度 + 纹理均匀度 + 边界锐度
    if has_alpha and candidates:
        try:
            alpha = np.array(front_img)[:, :, 3]
            gap_piece_mask = (alpha > 10).astype(np.uint8)
            # 计算alpha遮罩边界
            dilated = cv2.dilate(gap_piece_mask, np.ones((3, 3), np.uint8), iterations=1)
            boundary_mask = (dilated - gap_piece_mask).astype(bool)

            if back_np.ndim == 3:
                bright_img = np.mean(back_np[:, :, :3].astype(float), axis=2)
            else:
                bright_img = back_np.astype(float)

            # Sobel梯度图（用于边界锐度检测）
            grad_x = cv2.Sobel(back_gray, cv2.CV_64F, 1, 0, ksize=3)
            grad_y = cv2.Sobel(back_gray, cv2.CV_64F, 0, 1, ksize=3)
            grad_mag = np.sqrt(grad_x**2 + grad_y**2)

            # 对每个候选位置做缺口验证
            validated_candidates = []
            for cx, cs, cm in candidates:
                if cm not in ("alpha_shape",):
                    validated_candidates.append((cx, cs, cm))
                    continue

                # 计算该位置的综合缺口特征分数
                best_val_score = 0
                for y_check in range(10, back_height - piece_h - 10, 6):
                    x_left = cx - piece_w // 2
                    if x_left < 0 or x_left + piece_w > back_width:
                        continue
                    region = bright_img[y_check:y_check + piece_h, x_left:x_left + piece_w]
                    if region.shape != gap_piece_mask.shape:
                        continue
                    inner_vals = region[gap_piece_mask > 0]
                    if len(inner_vals) == 0:
                        continue
                    inner_mean = np.mean(inner_vals)
                    inner_std = np.std(inner_vals) if len(inner_vals) > 1 else 999

                    # 周围区域
                    margin_v = 12
                    y1 = max(0, y_check - margin_v)
                    y2 = min(back_height, y_check + piece_h + margin_v)
                    x1 = max(0, x_left - margin_v)
                    x2 = min(back_width, x_left + piece_w + margin_v)
                    surround = bright_img[y1:y2, x1:x2]
                    sy = y_check - y1
                    sx = x_left - x1
                    sur_mask = np.ones(surround.shape, dtype=bool)
                    if sy >= 0 and sy + piece_h <= surround.shape[0] and sx >= 0 and sx + piece_w <= surround.shape[1]:
                        sur_mask[sy:sy + piece_h, sx:sx + piece_w] = False
                    outer_vals = surround[sur_mask]
                    if len(outer_vals) == 0:
                        continue
                    outer_mean = np.mean(outer_vals)
                    outer_std = np.std(outer_vals) if len(outer_vals) > 1 else 0

                    # 1. 暗度分
                    darkness_diff = outer_mean - inner_mean
                    dark_score = max(0, min(darkness_diff / 30.0, 1.0))

                    # 2. 纹理均匀度分
                    if outer_std > 1:
                        uniform_ratio = inner_std / outer_std
                        uniform_score = max(0, min((1.0 - uniform_ratio) * 4.0, 1.0))
                    else:
                        uniform_score = 0

                    # 3. 边界锐度分（alpha遮罩边界处的梯度强度）
                    if boundary_mask.any():
                        bg_region = grad_mag[y_check:y_check + piece_h, x_left:x_left + piece_w]
                        if bg_region.shape == boundary_mask.shape:
                            boundary_grads = bg_region[boundary_mask]
                            if len(boundary_grads) > 0:
                                mean_boundary_grad = np.mean(boundary_grads)
                                boundary_score = min(mean_boundary_grad / 50.0, 1.0)
                            else:
                                boundary_score = 0
                        else:
                            boundary_score = 0
                    else:
                        boundary_score = 0

                    # 综合分
                    val_score = dark_score * 0.3 + uniform_score * 0.35 + boundary_score * 0.35
                    if val_score > best_val_score:
                        best_val_score = val_score

                if best_val_score < 0.1:
                    new_score = cs * 0.1
                    logger.debug(f"alpha_shape验证: X={cx} 位置不像缺口(验证分={best_val_score:.3f}), 分数 {cs:.4f}->{new_score:.4f}")
                elif best_val_score < 0.25:
                    new_score = cs * 0.3
                    logger.debug(f"alpha_shape验证: X={cx} 位置较弱(验证分={best_val_score:.3f}), 分数 {cs:.4f}->{new_score:.4f}")
                elif best_val_score < 0.4:
                    new_score = cs * 0.6
                    logger.debug(f"alpha_shape验证: X={cx} 位置中等(验证分={best_val_score:.3f}), 分数 {cs:.4f}->{new_score:.4f}")
                else:
                    new_score = cs
                    logger.debug(f"alpha_shape验证: X={cx} 位置较强(验证分={best_val_score:.3f})")

                validated_candidates.append((cx, new_score, cm))

            candidates = validated_candidates
        except Exception as e:
            logger.debug(f"alpha_shape验证异常: {e}")

    # ===== 综合决策：聚类投票 =====
    # 将各方法的候选结果按位置聚类（±20px内归为一簇），用加权总分+一致性加成选出最佳簇
    # 设计思想：单一方法可能假阳性，但多个独立方法同时指向同一位置则可信度极高
    if not candidates:
        logger.warning("所有检测方法失败，识别无把握")
        return None, 0.0

    candidates.sort(key=lambda c: c[1], reverse=True)
    logger.info(f"所有候选结果: {[(x, f'{s:.4f}', m) for x, s, m in candidates]}")

    # 方法优先级权重：反映各方法的可靠性
    # alpha_shape(5.0)：最可靠，使用Alpha形状匹配+投票聚类，假阳性最低
    # canny_edge(2.0)：边缘匹配，较可靠但对暗色背景图效果下降
    # color_hist(2.0)：HSV颜色直方图，对颜色丰富的图可靠，对灰色调图效果差
    # gap_darkness(1.5)：暗度检测，简单但容易受图片暗角干扰
    # laplacian_match(1.5)：Laplacian纹理匹配，对纹理明显的图可靠
    # texture_uniform(1.0)：纹理均匀度，容易与自然平坦区混淆
    # shadow_detect(0.8)：阴影检测，依赖自适应阈值，稳定性较差
    # local_contrast(0.5)：局部对比度，最容易产生假阳性，权重最低
    method_priority = {"alpha_shape": 5.0, "gap_darkness": 1.5, "texture_uniform": 1.0, "laplacian_match": 1.5, "canny_edge": 2.0, "color_hist": 2.0, "shadow_detect": 0.8, "local_contrast": 0.5, "gray_mask": 1.0}

    # 聚类半径20px：同投票容差，拼图块宽55px内算同一位置
    cluster_radius = 20
    used = [False] * len(candidates)
    clusters = []

    for i, (x1, s1, m1) in enumerate(candidates):
        if used[i]:
            continue
        cluster = [(x1, s1, m1)]
        used[i] = True
        for j, (x2, s2, m2) in enumerate(candidates):
            if used[j]:
                continue
            if abs(x2 - x1) <= cluster_radius:
                cluster.append((x2, s2, m2))
                used[j] = True
        clusters.append(cluster)

    best_cluster = None
    best_cluster_score = 0

    for cluster in clusters:
        # 聚类中心用加权平均（高优先级方法对位置影响更大）
        total_weight = 0
        weighted_x = 0
        for x, score, method in cluster:
            w = score * method_priority.get(method, 0.5)
            weighted_x += x * w
            total_weight += w
        cluster_center = weighted_x / total_weight if total_weight > 0 else np.mean([x for x, s, m in cluster])

        cluster_weighted_sum = 0
        for x, score, method in cluster:
            priority = method_priority.get(method, 0.5)
            cluster_weighted_sum += score * priority

        # 一致性加成：多方法指向同一位置时加分，但用confidence_factor防止低分假共识
        # 例：3个方法都指向同一位置，但分数都很低，说明可能是背景自然特征而非缺口
        consistency_bonus = 1.0 + 0.5 * (len(cluster) - 1)
        # confidence_factor：平均原始分数越高，一致性加成越充分（0.85以上=100%加成）
        if len(cluster) >= 2:
            avg_raw_score = np.mean([s for _, s, _ in cluster])
            confidence_factor = min(avg_raw_score / 0.85, 1.0)  # 0.85以上=100%加成，以下按比例递减
            consistency_bonus = 1.0 + (consistency_bonus - 1.0) * confidence_factor
        cluster_score = cluster_weighted_sum * consistency_bonus

        method_names = [m for _, _, m in cluster]
        logger.debug(f"  聚类中心={cluster_center:.0f}, 方法数={len(cluster)}, 方法={method_names}, "
                     f"加权分={cluster_weighted_sum:.4f}, 一致性加成=x{consistency_bonus:.1f}, 总分={cluster_score:.4f}")

        if cluster_score > best_cluster_score:
            best_cluster_score = cluster_score
            best_cluster = cluster

    if best_cluster:
        # 最终位置用加权平均：高优先级方法的投票位置对最终坐标影响更大
        # 例：alpha_shape指向X=250，local_contrast指向X=260，最终更靠近250
        total_w = 0
        weighted_final = 0
        for x, s, m in best_cluster:
            w = s * method_priority.get(m, 0.5)
            weighted_final += x * w
            total_w += w
        final_x = int(weighted_final / total_w) if total_w > 0 else int(np.mean([x for x, s, m in best_cluster]))
        best_method = max(best_cluster, key=lambda c: c[1] * method_priority.get(c[2], 0.5))
        best_score = best_method[1]
        best_method_name = best_method[2]

        logger.info(f"最终选择: X={final_x}, 主方法={best_method_name}, 聚类方法数={len(best_cluster)}, 聚类总分={best_cluster_score:.4f}")

        # 使用聚类总分作为置信度（而非单一方法的原始分数）
        # 原因：多方法共识比单一高分更可靠，聚类总分反映了整体一致性
        cluster_confidence = min(best_cluster_score / 3.0, 1.0)  # 归一化到 0-1，3.0分以上=100%置信
        return final_x, cluster_confidence

    logger.warning("所有检测方法失败，识别无把握")
    return None, 0.0


def get_target_position(driver: webdriver.Chrome) -> tuple:
    """获取滑块需要拖动到的目标位置。

    Args:
        driver: Selenium WebDriver 实例。

    Returns:
        tuple: (target_x, match_score) 目标X坐标和匹配度分数。
    """
    # get_captcha_images 现在直接返回 base64 字符串
    back_base64, front_base64 = get_captcha_images(driver)

    if not back_base64 or not front_base64:
        logger.error("无法获取图片 base64 数据")
        return None, 0.0

    back_img = base64_to_image(back_base64)
    front_img = base64_to_image(front_base64, keep_alpha=True)

    logger.debug(f"背景图尺寸: {back_img.size}, 模式: {back_img.mode}")
    logger.debug(f"拼图块尺寸: {front_img.size}, 模式: {front_img.mode}")

    back_img.save("logs/debug_back.png")

    gap_x, match_score = find_gap_position(back_img, front_img)

    if gap_x is None or match_score < 0.25:
        logger.warning(f"识别无把握 (gap_x={gap_x}, 匹配度={match_score:.4f})，快速换图重试")
        return None, match_score

    try:
        slider = driver.find_element(By.CSS_SELECTOR, CAPTCHA_BTN_SELECTOR)
        slider_width = slider.size["width"]
        slider_x = slider.location["x"]
        logger.debug(f"滑块位置: x={slider_x}, 宽度: {slider_width}")
    except Exception:
        slider_width = 40
        logger.warning("无法获取滑块信息，使用默认值")

    try:
        track = driver.find_element(By.CSS_SELECTOR, CAPTCHA_BTN_TRACK_SELECTOR)
        track_width = track.size["width"]
        logger.debug(f"轨道宽度: {track_width}")
    except Exception:
        track_width = 300
        logger.warning("无法获取轨道信息，使用默认值")

    scale = track_width / BACK_IMG_WIDTH
    
    # 位置补偿：浏览器拖动通常会多移7-10px，向左补偿
    position_offset = -8
    # 拖动距离计算：
    # gap_x * scale: 图片坐标转换为屏幕像素
    # - slider_width / 2: click_and_hold抓取滑块中心，移动后滑块左边缘对齐缺口
    # + position_offset: 浏览器拖动惯性的负向补偿
    target_x = gap_x * scale - slider_width / 2 + position_offset

    logger.info(f"识别结果: 缺口坐标={gap_x}, 目标拖动距离={target_x:.1f}px (偏移{position_offset}px, 缩放比例: {scale:.3f}, 匹配度: {match_score:.4f})")
    
    # 三重图片一致性检查：确保拖动前图片没有被页面自动刷新
    # get_captcha_images 现在直接返回 base64 字符串，内置重试机制
    time.sleep(0.5)  # 等待页面稳定，提高可靠性
    try:
        fresh_back_base64, fresh_front_base64 = get_captcha_images(driver)
    except Exception:
        fresh_back_base64, fresh_front_base64 = "", ""
    if fresh_back_base64 and fresh_back_base64 != back_base64:
        logger.warning("验证码图片已在检测期间被页面自动刷新，重新检测新图片...")
        back_base64 = fresh_back_base64
        back_img = base64_to_image(back_base64)
        if fresh_front_base64:
            front_img = base64_to_image(fresh_front_base64, keep_alpha=True)
        back_img.save("logs/debug_back.png")
        gap_x, match_score = find_gap_position(back_img, front_img)
        if gap_x is None or match_score < 0.25:
            logger.warning(f"重新检测仍无把握 (gap_x={gap_x}, 匹配度={match_score:.4f})")
            return None, match_score
        target_x = gap_x * scale - slider_width / 2 + position_offset
        logger.info(f"重新检测结果: 缺口坐标={gap_x}, 目标拖动={target_x:.1f}px")

    # 最终图片一致性检查：确保拖动前图片没有被再次刷新（第三重保护）
    time.sleep(0.5)  # 等待页面稳定
    try:
        final_back_base64, _ = get_captcha_images(driver)
    except Exception:
        final_back_base64 = ""
    if final_back_base64 and final_back_base64 != back_base64:
        logger.warning("拖动前图片已再次刷新，放弃本次检测，将重试")
        return None, 0.0

    logger.info(f"最终缺口位置: X={gap_x}, 目标拖动距离: {target_x:.1f}px")
    return target_x, match_score

    # # ===== 以下为人工确认代码，生产环境已禁用 =====
    # while True:
    #     print(f"\n{'='*60}")
    #     print(f"识别到缺口位置: X={gap_x} (在500px宽的图中)")
    #     print(f"目标拖动距离: {target_x:.1f}px")
    #     print(f"匹配度: {match_score:.4f}")
    #     print(f"{'='*60}")
    #     print("请查看调试图片: logs/debug_back.png")
    #     print("输入 y 确认正确，或输入真实坐标值: ", end="", flush=True)
    #
    #     user_input = input().strip().lower()
    #
    #     # 确认前再次检查图片是否变化（用户看图+输入期间可能已刷新）
    #     # 每次重新查找DOM元素，确保获取最新图片
    #     try:
    #         fresh_elem_back, fresh_elem_front = get_captcha_images(driver)
    #         check_base64 = get_base64_image_data(fresh_elem_back)
    #     except Exception:
    #         fresh_elem_back, fresh_elem_front = get_captcha_images(driver)
    #         check_base64 = get_base64_image_data(fresh_elem_back)
    #
    #     if check_base64 and check_base64 != back_base64:
    #         logger.warning("用户确认期间图片已刷新，重新检测...")
    #         back_base64 = check_base64
    #         back_img_elem, front_img_elem = fresh_elem_back, fresh_elem_front
    #         back_img = base64_to_image(back_base64)
    #         front_base64_check = get_base64_image_data(front_img_elem)
    #         if front_base64_check:
    #             front_img = base64_to_image(front_base64_check, keep_alpha=True)
    #         back_img.save("logs/debug_back.png")
    #         front_img.save("logs/debug_front.png")
    #         gap_x, match_score = find_gap_position(back_img, front_img)
    #         if gap_x is None or match_score < 0.25:
    #             logger.warning(f"重新检测无把握 (gap_x={gap_x}, 匹配度={match_score:.4f})")
    #             return None, match_score
    #         target_x = gap_x * scale - slider_width / 2 + position_offset
    #         logger.info(f"重新检测结果: 缺口坐标={gap_x}, 目标拖动={target_x:.1f}px")
    #         print(f"\n>>> 图片已刷新，已重新检测，请重新确认 <<<")
    #         continue  # 重新显示确认提示
    #
    #     # 图片未变化，处理用户输入
    #     if user_input == 'y':
    #         logger.info("用户确认坐标正确")
    #         return target_x, match_score
    #     else:
    #         try:
    #             clean_input = user_input.replace('px', '').replace('Px', '').replace('PX', '').strip()
    #             real_gap_x = int(clean_input)
    #             real_target_x = real_gap_x * scale - slider_width / 2
    #             error_px = gap_x - real_gap_x
    #             logger.info(f"用户修正坐标: 缺口={real_gap_x}, 目标拖动={real_target_x:.1f}px, 偏差={error_px}px")
    #             return real_target_x, match_score
    #         except ValueError:
    #             logger.warning(f"用户输入无效: {user_input}，使用识别结果")
    #             return target_x, match_score


def generate_human_like_track(target_x: float, match_score: float) -> list:
    """生成模拟人类拖动轨迹。

    轨迹策略：前半段大步长快速滑动，后半段小步长缓慢逼近目标，
    模拟真人“先快后慢”的拖动习惯。使用整数像素避免浮点累积误差。

    Args:
        target_x: 目标 X 坐标。
        match_score: 匹配度分数（0-1），越高表示识别越准确。

    Returns:
        list: 轨迹点列表，每个点为 (x_offset, y_offset, duration_ms)。
    """
    track = []
    current_x = 0
    target_int = int(round(target_x))
    mid_point = target_int * 0.5

    # 拖动轨迹生成：
    # 前半段(current_x < mid_point)：步长10~20px，模拟快速拖动
    # 后半段：步长按剩余距离的比例缩小，模拟精确逼近
    # 使用整数像素：random.randint产生整数，避免浮点数累加导致的亚像素误差
    while current_x < target_int:
        remaining = target_int - current_x
        if current_x < mid_point:
            move = random.randint(10, 20)
        else:
            move = max(1, int(remaining * random.uniform(0.2, 0.4)))

        move = min(move, remaining)  # 不超过目标
        current_x += move

        y_offset = random.randint(-1, 1)
        duration = random.randint(1, 2)
        track.append((move, y_offset, duration))

    # 轨迹末尾追加一个停留点（0移动，10~20ms），模拟人类在目标位置的短暂停顿
    track.append((0, 0, random.randint(10, 20)))

    return track


def drag_slider(driver: webdriver.Chrome, target_x: float, match_score: float) -> bool:
    """拖动滑块到目标位置。

    Args:
        driver: Selenium WebDriver 实例。
        target_x: 目标 X 坐标（相对于滑块起始位置）。
        match_score: 匹配度分数（0-1），越高表示识别越准确。

    Returns:
        bool: 拖动是否成功。
    """
    slider = driver.find_element(By.CSS_SELECTOR, CAPTCHA_BTN_SELECTOR)
    track = generate_human_like_track(target_x, match_score)

    logger.info(f"开始拖动滑块，目标位置: {target_x:.1f}px，轨迹点数: {len(track)}")
    logger.info("使用极速拖动模式")

    actions = ActionChains(driver)

    # 逐个执行轨迹点并调用perform()：
    # 为什么不用单次ActionChains链式调用：
    # 链式调用会累积浮点偏移，而每次perform()后执行下一次确保整数像素精度
    actions.click_and_hold(slider).perform()
    time.sleep(random.uniform(0.1, 0.2))

    total_moved = 0
    # 逐个执行确保精度，但用极短延迟提升速度
    for x_offset, y_offset, duration in track:
        actions.move_by_offset(xoffset=int(x_offset), yoffset=y_offset).perform()
        total_moved += x_offset
        time.sleep(max(duration / 1000.0, 0.001))  # 最少1ms延迟

    logger.info(f"实际移动距离: {total_moved:.1f}px")

    actions.release().perform()
    logger.info("滑块拖动完成，等待验证结果...")

    return True


def check_captcha_result(driver: webdriver.Chrome) -> bool:
    """检查验证码验证结果。

    判断策略：验证码容器消失是最可靠的成功指标。
    不可靠的指标：body文本包含"成功"（页面本身可能包含这些词）。

    Args:
        driver: Selenium WebDriver 实例。

    Returns:
        bool: 验证是否成功。
    """
    try:
        time.sleep(1.5)  # 等待服务器验证结果（验证码服务需约 1~1.5 秒返回验证结果）

        # 方法1: 检查验证码容器是否消失或隐藏
        try:
            container = driver.find_element(By.CSS_SELECTOR, CAPTCHA_CONTAINER_SELECTOR)
            is_displayed = container.is_displayed()
            logger.debug(f"验证码容器状态: is_displayed={is_displayed}")
            
            if not is_displayed:
                logger.info("验证码容器已隐藏，验证成功")
                return True
        except Exception:
            logger.info("验证码容器已消失，验证成功")
            return True

        # 方法2: 检查页面URL是否变化（验证成功后会跳转到结果页）
        current_url = driver.current_url
        logger.info(f"当前URL: {current_url}")
        if "result" in current_url or "detail" in current_url:
            logger.info("URL已变化到结果页面，验证成功")
            return True

        # 方法3: 检查是否有结果页面的元素出现
        # 注意：必须确认容器已消失才算成功，避免误判
        try:
            result_element = driver.find_element(By.ID, "contentDetail")
            # 只有容器也消失了才算成功
            try:
                container = driver.find_element(By.CSS_SELECTOR, CAPTCHA_CONTAINER_SELECTOR)
                if not container.is_displayed():
                    logger.info("检测到结果页面元素且容器已隐藏，验证成功")
                    return True
            except Exception:
                logger.info("检测到结果页面元素且容器已消失，验证成功")
                return True
        except Exception:
            pass

        # 方法4: 检查验证码容器是否有成功样式
        try:
            container = driver.find_element(By.CSS_SELECTOR, CAPTCHA_CONTAINER_SELECTOR)
            class_name = container.get_attribute("class") or ""
            style = container.get_attribute("style") or ""
            logger.debug(f"验证码容器class: {class_name}")
            logger.debug(f"验证码容器style: {style}")
            
            if "none" in style or "hidden" in style:
                logger.info("验证码容器已隐藏(style)，验证成功")
                return True
        except Exception:
            pass

        # 方法5已移除：body文本包含"成功"/"通过"等字样太不可靠，
        # 页面本身可能包含这些词汇，导致误判

        logger.warning("验证码容器仍然可见，验证失败")
        return False

    except Exception as e:
        logger.error(f"检查验证码结果时出错: {e}")
        return False


def handle_captcha(driver: webdriver.Chrome, max_retries: int = 6, captcha_max_retries: int = 20) -> bool:
    """处理验证码的完整流程。

    流程：等待弹窗 → 识别缺口 → 拖动滑块 → 检查结果
    失败时关闭弹窗重新触发验证码，最多重试6次。

    Args:
        driver: Selenium WebDriver 实例。
        max_retries: 验证码识别最大重试次数（拖动失败重试）。
        captcha_max_retries: 等待验证码弹窗出现的最大点击次数。

    Returns:
        bool: 验证码是否验证成功。

    Raises:
        CaptchaTimeoutError: 验证码图片超时未出现。
    """
    for attempt in range(1, max_retries + 1):
        logger.info(f"=== 第 {attempt} 次尝试验证 ===")

        # wait_for_captcha会在超时时抛出CaptchaTimeoutError，直接向上传播
        wait_for_captcha(driver, max_retries=captcha_max_retries)

        time.sleep(0.3)  # 等待图片加载稳定，避免获取到未完全渲染的图片

        try:
            target_x, match_score = get_target_position(driver)
        except Exception as e:
            logger.error(f"获取目标位置失败: {e}", exc_info=True)
            if attempt < max_retries:
                time.sleep(1)
                continue
            return False

        if target_x is None:
            logger.warning("识别无把握，快速刷新验证码")
            # 识别无把握时，关闭弹窗重新触发验证码（换一张新图片）
            # 关闭弹窗优先级：关闭按钮 > 背景点击 > ESC键
            try:
                close_btn = driver.find_element(By.CSS_SELECTOR, ".code-close")
                close_btn.click()
            except Exception:
                try:
                    code_bg = driver.find_element(By.CSS_SELECTOR, ".code-bg")
                    code_bg.click()
                except Exception:
                    try:
                        driver.find_element(By.TAG_NAME, "body").send_keys(Keys.ESCAPE)
                    except Exception:
                        pass
            time.sleep(0.5)
            if attempt < max_retries:
                continue
            return False

        try:
            drag_slider(driver, target_x, match_score)
        except Exception as e:
            logger.error(f"拖动滑块失败: {e}", exc_info=True)
            if attempt < max_retries:
                time.sleep(0.5)
                continue
            return False

        if check_captcha_result(driver):
            logger.info("验证码验证成功！")
            return True

        logger.warning(f"第 {attempt} 次验证失败，关闭弹窗准备重试...")
        # 验证失败时关闭弹窗，同样使用三级降级策略
        try:
            close_btn = driver.find_element(By.CSS_SELECTOR, ".code-close")
            close_btn.click()
        except Exception:
            try:
                code_bg = driver.find_element(By.CSS_SELECTOR, ".code-bg")
                code_bg.click()
            except Exception:
                try:
                    driver.find_element(By.TAG_NAME, "body").send_keys(Keys.ESCAPE)
                except Exception:
                    pass
        time.sleep(1.5)  # 验证失败后等待更长时间，提高稳定性

    logger.error(f"验证码验证失败，已重试 {max_retries} 次")
    return False
