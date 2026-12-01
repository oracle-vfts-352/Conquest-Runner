import { useMemo } from 'react'
import MapView from './features/map/MapView'
import { routeToLineFeature } from './features/recording/routeGeoJson'
import { calculateRouteDistanceMeters } from './features/recording/routeMetrics'
import { useRouteRecorder } from './features/recording/useRouteRecorder'
import './App.css'

const DEFAULT_CENTER: readonly [number, number] = [135.1955, 34.6901]

function formatDistance(meters: number): string {
  return meters >= 1000 ? `${(meters / 1000).toFixed(2)} km` : `${Math.round(meters)} m`
}

function App() {
  const recorder = useRouteRecorder()
  const route = recorder.route
  const routeLines = useMemo(
    () => ({
      type: 'FeatureCollection' as const,
      features: route && route.samples.length >= 2
        ? [routeToLineFeature(route, recorder.status === 'recording' ? 'recording' : 'preview')]
        : [],
    }),
    [route, recorder.status],
  )
  const center: readonly [number, number] = recorder.latestSample
    ? [recorder.latestSample.longitude, recorder.latestSample.latitude]
    : DEFAULT_CENTER
  const distance = route ? calculateRouteDistanceMeters(route.samples) : 0
  const isRecording = recorder.status === 'recording' || recorder.status === 'requesting-permission'

  return (
    <main className="app-shell">
      <header className="app-header">
        <div>
          <p className="app-eyebrow">RUN · CAPTURE · CONQUER</p>
          <h1>ConquestRunner</h1>
          <p className="app-subtitle">走ったルートを記録して、地図上の陣地を獲得しよう。</p>
        </div>
        <div className="app-distance" aria-live="polite">
          <span>今回の距離</span>
          <strong>{formatDistance(distance)}</strong>
        </div>
      </header>

      <section className="map-panel" aria-label="ランニングマップ">
        <MapView center={center} zoom={15} routeLines={routeLines} activePosition={recorder.latestSample} />
      </section>

      <section className="recording-panel" aria-label="GPS記録">
        <div className="recording-copy">
          <h2>{isRecording ? 'ランニングを記録中' : 'ランニング記録'}</h2>
          <p role="status">
            {recorder.status === 'recording'
              ? `${route?.samples.length ?? 0} 件のGPSポイントを記録中`
              : recorder.status === 'requesting-permission'
                ? '位置情報の許可を待っています…'
                : recorder.status === 'stopped'
                  ? '記録を停止しました。ルートを確認できます。'
                  : '準備ができたら記録を開始してください。'}
          </p>
          {recorder.error ? <p className="recording-error" role="alert">{recorder.error.message}</p> : null}
          {recorder.warning ? <p className="recording-warning">{recorder.warning}</p> : null}
        </div>
        <div className="recording-actions">
          {isRecording ? (
            <button className="action-button action-button--stop" type="button" onClick={recorder.stop}>記録を停止</button>
          ) : (
            <button className="action-button" type="button" onClick={recorder.start}>
              {recorder.status === 'stopped' || recorder.status === 'error' ? '新しく記録' : '記録を開始'}
            </button>
          )}
          {route ? <button className="action-button action-button--secondary" type="button" onClick={recorder.discard}>記録を破棄</button> : null}
        </div>
      </section>
    </main>
  )
}

export default App
