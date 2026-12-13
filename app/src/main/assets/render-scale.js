/*
 * Render scale: mengatur resolusi canvas game lewat window.devicePixelRatio.
 *
 * Engine (Cocos 3.8) menghitung ukuran canvas = ukuran viewport x min(devicePixelRatio, 2),
 * jadi basisnya dibatasi 2 agar 50% benar-benar separuh dari resolusi 100%.
 * Harus dijalankan sebelum engine dimuat. Nilai awal: window.__gdRenderScale.
 */
(function () {
    'use strict';
    var own = Object.getOwnPropertyDescriptor(window, 'devicePixelRatio');
    var initial = window.devicePixelRatio || 1;
    var scale = window.__gdRenderScale || 1;

    Object.defineProperty(window, 'devicePixelRatio', {
        configurable: true,
        get: function () {
            var real = (own && own.get ? own.get.call(window) : initial) || 1;
            return scale >= 1 ? real : Math.min(real, 2) * scale;
        }
    });

    window.__gdSetRenderScale = function (value) {
        scale = value;
        // Engine mengabaikan resize jika ukuran frame tidak berubah. Karena itu innerHeight
        // digeser 1px sesaat lalu dikembalikan, agar ukuran canvas dihitung ulang.
        var desc = Object.getOwnPropertyDescriptor(window, 'innerHeight');
        var height = window.innerHeight;
        Object.defineProperty(window, 'innerHeight', { configurable: true, get: function () { return height - 1; } });
        window.dispatchEvent(new Event('resize'));
        Object.defineProperty(window, 'innerHeight', desc);
        window.dispatchEvent(new Event('resize'));
    };
})();
