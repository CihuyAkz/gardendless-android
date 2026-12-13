// gardendless-android

// Copyright (C) 2026  Caten Hu

// This program is free software: you can redistribute it and/or modify
// it under the terms of the GNU General Public License as published by
// the Free Software Foundation, either version 3 of the License, or
// (at your option) any later version.

// This program is distributed in the hope that it will be useful,
// but WITHOUT ANY WARRANTY; without even the implied warranty of
// MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
// GNU General Public License for more details.

package com.fct.gardendless

import android.content.Context
import android.util.AttributeSet
import android.widget.FrameLayout
import kotlin.math.roundToInt

/**
 * 游戏画面容器（黑底）。
 *
 * 唯一的子 View（WebView）始终铺满整个容器，不再限制宽高比，
 * 因此 16:9、19:9、20:9、21:9 乃至更宽的屏幕都会被完整利用，没有黑边。
 *
 * 渲染比例（renderScale）：
 * 子 View 以「容器尺寸 × renderScale」布局，再由 GPU 放大回容器尺寸。
 * 网页视口因此变小、画布像素变少，渲染负载按比例下降（更流畅），代价是画面变模糊。
 * 触摸坐标由框架按子 View 的缩放矩阵自动换算到其局部坐标，
 * 与 MouseGameWebView 以局部坐标注入事件的做法一致，无需额外处理。
 */
class AspectRatioFrameLayout @JvmOverloads constructor(
    context: Context, attrs: AttributeSet? = null
) : FrameLayout(context, attrs) {

    /** 渲染比例，取值 (0, 1]；1 表示原生分辨率。修改后立即重新布局。 */
    var renderScale: Float = 1f
        set(value) {
            val v = value.coerceIn(MIN_RENDER_SCALE, 1f)
            if (v != field) {
                field = v
                requestLayout()
            }
        }

    override fun onMeasure(widthMeasureSpec: Int, heightMeasureSpec: Int) {
        super.onMeasure(widthMeasureSpec, heightMeasureSpec)

        // 没有子 View 时无需自定义测量
        val child = getChildAt(0) ?: return

        // 以「容器尺寸 × 渲染比例」精确测量子 View
        val w = (measuredWidth * renderScale).roundToInt().coerceAtLeast(1)
        val h = (measuredHeight * renderScale).roundToInt().coerceAtLeast(1)
        child.measure(
            MeasureSpec.makeMeasureSpec(w, MeasureSpec.EXACTLY),
            MeasureSpec.makeMeasureSpec(h, MeasureSpec.EXACTLY)
        )
    }

    override fun onLayout(changed: Boolean, left: Int, top: Int, right: Int, bottom: Int) {
        val child = getChildAt(0) ?: return
        val cw = child.measuredWidth
        val ch = child.measuredHeight

        // 子 View 贴左上角布局，再以左上角为支点放大到恰好铺满容器
        child.layout(0, 0, cw, ch)
        child.pivotX = 0f
        child.pivotY = 0f
        child.scaleX = if (cw > 0) (right - left).toFloat() / cw else 1f
        child.scaleY = if (ch > 0) (bottom - top).toFloat() / ch else 1f
    }

    private companion object {
        /** 下限，防止尺寸被缩到不可用 */
        const val MIN_RENDER_SCALE = 0.25f
    }
}
