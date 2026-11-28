// Nour Files app icon designs: an Earth globe drawn from rough real coastlines
// (orthographic projection centred on Africa, Europe and the Gulf).
//
//   swift tools/globe-icons.swift sheet <out.png>              comparison sheet of all designs
//   swift tools/globe-icons.swift iconset <A-F> <out.iconset>  full iconset for one design
import AppKit
import CoreGraphics

typealias Poly = [[Double]]

func col(_ v: UInt32, _ a: CGFloat = 1) -> CGColor {
    CGColor(srgbRed: CGFloat((v >> 16) & 0xff) / 255, green: CGFloat((v >> 8) & 0xff) / 255, blue: CGFloat(v & 0xff) / 255, alpha: a)
}

// MARK: - Coastlines (lon, lat), simplified

let africa: Poly = [[-5.9,35.8],[-2.0,35.1],[1.0,36.5],[3.0,36.8],[6.6,37.1],[9.9,37.3],[11.1,36.9],[10.3,35.7],[11.1,35.2],[10.1,34.3],[11.5,33.1],[13.2,32.9],[15.4,31.8],[17.5,31.0],[19.6,30.4],[20.1,31.5],[20.1,32.4],[22.0,32.9],[24.0,32.0],[25.2,31.6],[27.0,31.4],[29.0,30.9],[29.9,31.2],[31.0,31.6],[32.3,31.3],[32.6,30.0],[32.6,29.6],[33.5,27.8],[34.6,26.0],[35.6,23.9],[36.9,22.0],[37.2,21.0],[37.4,19.0],[38.5,18.0],[39.5,15.6],[40.8,14.4],[41.7,13.4],[42.8,12.6],[43.3,11.6],[44.6,10.4],[46.5,10.7],[48.9,11.3],[51.2,11.8],[51.1,10.5],[50.8,9.2],[49.7,7.0],[48.0,4.5],[46.3,2.3],[44.0,1.0],[42.0,-0.9],[40.9,-2.2],[39.7,-4.0],[39.2,-6.8],[39.5,-8.5],[40.5,-10.5],[40.6,-14.5],[39.5,-16.5],[37.0,-18.0],[35.0,-19.8],[35.4,-22.0],[35.5,-24.0],[33.0,-25.5],[32.6,-26.5],[32.4,-28.6],[31.0,-29.9],[29.5,-31.5],[27.9,-33.0],[25.6,-34.0],[22.5,-34.0],[20.0,-34.8],[18.5,-34.3],[18.3,-32.5],[17.3,-29.5],[16.4,-28.6],[15.2,-26.6],[14.5,-22.9],[13.4,-20.5],[11.8,-17.6],[12.0,-15.0],[13.6,-12.0],[13.2,-9.0],[12.3,-6.1],[11.8,-4.8],[9.5,-1.0],[9.5,1.0],[9.8,3.0],[9.4,3.9],[8.5,4.5],[7.0,4.4],[6.0,4.3],[4.0,6.4],[2.7,6.4],[1.2,6.1],[-0.2,5.6],[-2.0,4.8],[-4.0,5.3],[-7.5,4.4],[-9.5,5.5],[-10.8,6.3],[-12.5,7.5],[-13.2,8.5],[-14.6,10.3],[-15.5,11.5],[-16.7,12.5],[-17.4,14.7],[-16.5,16.3],[-16.1,18.5],[-16.5,19.4],[-17.0,21.0],[-16.0,23.5],[-14.5,26.0],[-13.2,27.6],[-11.0,28.8],[-9.8,29.5],[-9.6,31.5],[-8.7,32.9],[-7.6,33.6],[-6.8,34.1]]

let eurasia: Poly = [[-5.6,36.0],[-4.4,36.7],[-2.1,36.7],[-0.5,38.3],[-0.3,39.5],[0.9,40.8],[2.2,41.4],[3.2,42.3],[3.1,43.1],[4.5,43.4],[6.0,43.1],[7.5,43.8],[8.9,44.4],[10.2,43.9],[10.5,42.9],[12.3,41.7],[13.7,41.2],[14.3,40.8],[15.0,40.2],[15.7,38.0],[16.1,38.0],[16.6,38.8],[17.1,39.4],[17.2,40.4],[18.5,40.1],[18.0,40.6],[16.9,41.1],[15.9,41.6],[14.6,42.2],[13.7,43.4],[12.4,44.2],[12.3,45.2],[13.0,45.7],[13.8,45.6],[13.6,45.1],[14.3,45.2],[15.2,44.2],[16.4,43.5],[17.5,43.0],[18.5,42.4],[19.3,41.9],[19.4,40.4],[20.0,39.6],[20.7,38.8],[21.1,37.8],[21.7,36.8],[22.5,36.4],[23.2,36.4],[22.8,37.6],[23.7,37.9],[24.0,38.2],[23.0,39.0],[22.6,40.0],[22.9,40.6],[23.8,40.6],[24.4,40.9],[26.0,40.8],[26.4,40.2],[26.2,39.4],[26.9,39.0],[27.1,38.4],[26.4,38.2],[27.3,37.4],[27.4,37.0],[28.2,36.7],[29.1,36.6],[30.6,36.8],[31.8,36.6],[32.8,36.1],[34.0,36.3],[35.0,36.7],[36.2,36.6],[35.8,35.8],[35.9,35.0],[35.5,33.9],[35.1,33.1],[34.8,32.1],[34.3,31.3],[33.0,31.1],[32.6,30.9],[32.6,30.0],[32.9,29.5],[33.6,28.3],[34.3,27.8],[34.6,28.5],[34.9,29.5],[35.6,27.3],[36.6,25.8],[37.5,24.3],[38.5,23.0],[39.2,21.5],[40.0,20.2],[40.8,19.0],[41.6,17.5],[42.5,16.4],[42.8,15.0],[43.2,13.3],[43.5,12.7],[44.5,12.8],[45.0,12.8],[46.5,13.4],[48.0,14.0],[49.5,14.7],[51.0,15.2],[52.2,15.9],[53.5,16.7],[55.0,17.3],[56.5,17.9],[57.4,18.8],[57.8,19.6],[58.6,20.4],[59.4,21.5],[59.8,22.5],[58.6,23.6],[57.8,23.8],[56.6,24.5],[56.4,25.6],[56.3,26.4],[56.0,25.8],[55.5,25.5],[55.3,25.25],[54.6,24.6],[54.4,24.4],[53.5,24.1],[52.0,23.9],[51.6,24.3],[51.6,25.3],[51.5,26.1],[51.1,26.0],[50.8,24.8],[50.5,25.5],[50.1,26.2],[49.6,26.9],[48.9,27.6],[48.4,28.5],[47.9,29.3],[48.0,29.9],[48.6,30.0],[49.2,30.2],[50.2,30.0],[50.8,28.9],[51.4,27.9],[52.6,27.4],[54.0,26.7],[55.5,26.7],[56.3,27.2],[57.0,26.8],[57.4,25.8],[58.9,25.5],[61.6,25.2],[63.5,25.3],[65.5,25.4],[66.7,25.4],[67.4,24.0],[68.2,23.7],[68.7,23.3],[69.8,22.4],[70.3,21.0],[71.2,20.8],[72.6,21.3],[72.9,20.2],[72.8,19.0],[73.1,17.5],[73.5,16.0],[74.1,14.8],[74.7,13.2],[75.4,11.8],[76.0,10.6],[76.6,8.9],[77.5,8.1],[78.2,8.9],[79.2,9.3],[79.9,10.3],[79.9,11.5],[80.3,13.1],[80.2,15.0],[81.3,16.4],[82.3,17.0],[83.9,18.3],[85.1,19.5],[86.5,20.2],[87.0,21.5],[88.2,21.6],[89.0,21.9],[90.5,22.1],[91.8,22.3],[92.3,21.0],[93.0,19.9],[94.2,18.8],[94.4,17.5],[94.3,16.0],[95.4,15.8],[96.4,16.6],[97.4,16.5],[97.7,15.3],[98.2,13.7],[98.6,12.0],[98.5,10.0],[98.3,8.3],[98.8,7.9],[100.3,6.5],[100.4,5.0],[101.0,3.7],[101.4,2.8],[102.5,1.9],[103.5,1.3],[104.2,1.4],[103.5,2.8],[103.4,4.2],[103.0,5.5],[102.2,6.2],[101.0,6.9],[100.4,7.5],[99.9,9.2],[99.2,10.4],[99.5,12.0],[100.0,13.2],[100.6,13.5],[101.2,12.7],[102.3,12.2],[102.8,11.6],[103.6,10.5],[104.5,10.4],[105.1,9.0],[106.2,9.5],[106.8,10.4],[107.8,10.8],[108.9,11.3],[109.2,12.2],[109.3,13.6],[108.8,15.4],[108.2,16.1],[107.3,16.9],[106.5,18.0],[105.7,19.0],[106.0,19.9],[106.7,20.7],[107.4,21.3],[108.5,21.6],[109.7,21.5],[110.4,20.4],[110.5,21.2],[111.7,21.6],[113.2,22.0],[114.2,22.3],[115.5,22.7],[116.9,23.4],[117.7,24.5],[118.8,25.0],[119.6,25.9],[120.0,26.8],[120.8,28.0],[121.7,29.5],[121.9,30.9],[121.0,32.5],[120.7,34.0],[119.3,34.9],[120.3,36.0],[121.6,36.9],[122.5,37.4],[121.0,37.7],[119.0,37.2],[118.8,38.0],[117.7,38.9],[118.5,39.2],[121.0,40.8],[124.0,40.0],[130.0,42.5],[135.0,43.8],[140.0,48.5],[140.5,52.0],[141.0,58.0],[150.0,60.0],[160.0,62.0],[170.0,65.0],[180.0,66.0],[170.0,70.0],[160.0,70.0],[150.0,71.5],[140.0,72.5],[130.0,71.0],[128.0,72.5],[120.0,73.0],[113.0,73.7],[110.0,76.5],[105.0,77.5],[100.0,76.4],[95.0,76.0],[90.0,75.5],[87.0,74.0],[82.0,73.0],[80.0,72.0],[75.0,72.5],[72.0,71.0],[73.0,68.5],[70.0,67.0],[68.0,68.5],[66.0,69.5],[60.0,69.0],[57.0,68.5],[54.0,68.2],[50.0,67.8],[44.0,68.0],[41.0,67.7],[38.0,68.3],[35.0,69.2],[33.0,69.4],[30.5,69.8],[28.0,70.9],[25.5,71.1],[23.0,70.6],[20.0,70.0],[17.5,69.5],[15.0,68.3],[13.0,67.5],[12.5,66.0],[11.0,64.8],[10.0,63.6],[8.5,63.4],[6.5,62.5],[5.0,61.6],[5.0,60.0],[5.5,58.9],[6.6,58.1],[8.0,58.1],[9.5,58.9],[10.5,59.3],[10.7,59.9],[11.2,59.2],[11.8,58.4],[12.0,57.7],[12.6,56.6],[12.9,55.6],[14.2,55.4],[14.6,56.1],[16.0,56.2],[16.5,57.2],[16.7,58.4],[17.5,58.8],[18.6,59.4],[18.9,60.1],[17.3,60.6],[17.4,61.7],[17.8,62.6],[19.0,63.5],[20.8,63.9],[21.8,64.8],[22.4,65.6],[24.0,65.8],[25.4,65.2],[24.4,64.2],[23.0,63.6],[21.5,63.0],[21.3,62.0],[21.5,61.0],[21.5,60.6],[22.3,60.4],[23.5,59.95],[25.0,60.2],[26.6,60.4],[28.0,60.5],[29.7,60.2],[30.3,59.9],[28.6,59.7],[27.9,59.4],[26.0,59.6],[24.7,59.45],[23.5,59.2],[23.5,58.4],[24.3,58.3],[24.4,57.6],[24.1,57.0],[23.3,57.1],[22.6,57.6],[21.4,57.3],[21.0,56.5],[21.1,55.7],[21.2,55.2],[20.5,54.9],[19.6,54.4],[18.6,54.4],[17.0,54.7],[15.6,54.2],[14.3,53.9],[13.0,54.4],[12.1,54.2],[10.9,54.0],[10.3,54.4],[9.9,55.2],[10.2,56.2],[10.6,57.4],[10.6,57.75],[9.7,57.2],[8.6,57.1],[8.1,56.6],[8.2,55.5],[8.6,54.9],[8.9,54.2],[8.6,53.6],[7.2,53.5],[6.2,53.4],[4.9,53.0],[4.6,52.5],[4.1,51.9],[3.4,51.4],[2.6,51.1],[1.6,50.9],[1.6,50.2],[0.2,49.7],[-0.2,49.3],[-1.3,49.4],[-1.6,49.7],[-1.9,49.6],[-1.5,48.7],[-3.0,48.8],[-4.7,48.5],[-4.4,47.9],[-3.0,47.5],[-2.2,47.2],[-1.8,46.5],[-1.2,46.0],[-1.2,45.1],[-1.4,44.0],[-1.6,43.4],[-2.9,43.4],[-4.5,43.4],[-5.9,43.6],[-7.7,43.7],[-8.4,43.4],[-9.3,42.9],[-8.9,42.1],[-8.8,41.1],[-9.0,40.2],[-9.5,38.8],[-8.9,38.4],[-8.8,37.9],[-9.0,37.0],[-7.9,37.0],[-7.4,37.2],[-6.4,36.8],[-6.3,36.5]]

let islands: [Poly] = [
    [[-5.7,50.1],[-4.2,50.4],[-3.0,50.7],[-1.3,50.8],[0.3,50.8],[1.4,51.2],[1.0,51.8],[1.7,52.6],[1.3,52.95],[0.3,53.1],[0.1,53.6],[-0.4,54.4],[-1.2,54.6],[-1.6,55.6],[-2.1,56.0],[-2.6,56.3],[-2.1,57.1],[-1.8,57.6],[-3.3,57.7],[-4.0,57.6],[-3.1,58.6],[-5.0,58.6],[-5.2,58.0],[-5.7,57.3],[-5.6,56.4],[-5.8,55.6],[-4.9,55.7],[-5.0,54.9],[-3.5,54.9],[-3.2,54.1],[-2.9,53.4],[-3.1,53.2],[-4.4,53.4],[-4.7,52.8],[-4.1,52.4],[-4.2,52.0],[-5.2,51.9],[-4.9,51.6],[-3.4,51.4],[-3.0,51.2],[-4.2,51.2],[-4.6,50.9]],
    [[-6.0,52.2],[-6.1,53.0],[-6.2,53.5],[-6.0,54.1],[-5.5,54.6],[-6.0,55.2],[-7.3,55.4],[-8.2,54.9],[-8.6,54.3],[-9.9,54.2],[-9.8,53.4],[-10.2,52.2],[-9.6,51.6],[-8.4,51.6],[-7.2,52.1]],
    [[-22.0,64.0],[-23.9,64.8],[-22.4,65.4],[-24.2,65.6],[-22.6,66.4],[-20.0,66.1],[-16.4,66.5],[-14.6,66.0],[-13.6,65.1],[-14.9,64.3],[-18.0,63.4],[-20.3,63.6]],
    [[80.0,9.7],[80.8,9.0],[81.3,8.5],[81.9,7.5],[81.7,6.4],[80.6,5.9],[80.0,6.4],[79.8,7.5],[79.9,8.6]],
    [[12.4,38.0],[13.3,38.2],[15.6,38.3],[15.1,37.3],[15.1,36.7],[14.3,37.0],[12.4,37.7]],
    [[8.4,41.2],[9.6,41.0],[9.7,39.9],[9.5,39.1],[8.9,38.9],[8.4,39.0],[8.4,40.4],[8.2,40.9]],
    [[9.4,43.0],[9.6,42.2],[9.2,41.4],[8.6,41.7],[8.7,42.6]],
    [[23.5,35.6],[24.3,35.4],[25.5,35.3],[26.3,35.2],[25.9,35.0],[24.7,35.0],[23.5,35.3]],
    [[32.3,34.8],[33.0,34.6],[34.0,35.0],[34.6,35.7],[33.6,35.4],[32.9,35.4],[32.3,35.1]],
    [[95.3,5.6],[97.5,5.2],[98.7,3.8],[100.4,2.2],[103.0,0.5],[104.4,-1.0],[106.0,-3.1],[105.8,-5.9],[104.6,-5.9],[103.4,-4.9],[102.3,-4.0],[101.0,-2.6],[100.3,-1.0],[99.2,0.2],[98.6,1.7],[97.0,3.4]],
    [[105.2,-6.8],[106.0,-5.9],[108.3,-6.3],[110.4,-6.9],[112.6,-6.9],[114.6,-7.7],[114.4,-8.7],[112.0,-8.3],[110.0,-8.1],[108.0,-7.8],[106.4,-7.4]],
    [[109.0,1.6],[109.6,2.1],[111.0,1.6],[113.0,3.2],[115.4,5.0],[116.8,6.9],[118.0,6.0],[119.3,5.1],[118.0,4.4],[117.8,2.0],[118.9,1.0],[117.5,0.0],[116.7,-1.6],[116.5,-3.3],[114.6,-4.1],[113.0,-3.2],[111.5,-3.4],[110.2,-2.9],[109.6,-1.0],[109.0,0.4]],
    [[49.3,-12.0],[50.2,-14.3],[50.5,-15.5],[49.7,-16.8],[49.3,-18.5],[48.4,-21.6],[47.1,-24.9],[45.4,-25.6],[44.0,-25.0],[43.3,-22.0],[43.8,-21.0],[44.4,-19.8],[44.0,-17.5],[44.4,-16.2],[46.3,-15.7],[47.8,-14.3],[48.8,-12.5]],
    [[-43,59.8],[-41,63],[-38,65.7],[-32,68.3],[-23,70.4],[-22,72.5],[-20,75],[-18,78],[-17,80.5],[-25,82.5],[-40,83.5],[-55,82.5],[-63,81.5],[-70,78.5],[-66,76.3],[-58,75.8],[-55,73],[-53,70.5],[-51.5,67],[-50,64],[-48,61]],
    [[52,71.5],[56,74.5],[60,76.5],[68,76.8],[63,75],[57,72.5],[55,70.6]],
    [[11,78.8],[16,80],[22,80.3],[27,80],[22,78.3],[17,76.6],[13,77.5]],
    [[-53,46.6],[-52.7,47.6],[-53.5,49.3],[-55.5,49.9],[-56,51.6],[-57.5,50.3],[-59,47.6],[-56,47.6],[-55,46.9]],
    // South America
    [[-51.0,4.0],[-50.0,1.8],[-50.5,0.2],[-48.5,-1.0],[-46.0,-1.0],[-44.3,-2.5],[-42.0,-2.8],[-39.5,-3.0],[-37.2,-4.8],[-35.4,-5.3],[-34.8,-7.1],[-35.1,-8.9],[-36.4,-10.5],[-37.5,-12.0],[-38.5,-13.0],[-39.0,-15.0],[-39.2,-17.7],[-40.0,-19.8],[-40.9,-21.9],[-42.0,-22.9],[-44.5,-23.3],[-46.3,-24.0],[-48.0,-25.5],[-48.6,-27.5],[-49.0,-28.7],[-50.3,-30.5],[-51.5,-31.8],[-53.2,-33.6],[-54.9,-34.9],[-56.2,-34.9],[-57.6,-36.0],[-57.0,-37.5],[-58.5,-38.6],[-62.3,-38.8],[-62.2,-40.5],[-65.0,-41.0],[-65.0,-43.0],[-67.5,-46.0],[-66.0,-47.5],[-68.5,-50.5],[-69.0,-52.2],[-70.5,-53.5],[-73,-50],[-75,-46],[-73.5,-42],[-73.5,-37],[-71.5,-32],[-71.3,-27],[-70.2,-20],[-71.0,-17.5],[-76.0,-14.0],[-79.5,-8],[-81.2,-5.0],[-80.0,-2.5],[-80.5,0],[-78.5,2.5],[-77.5,4.5],[-77.3,7.9],[-75.5,10.5],[-73.0,11.5],[-71.5,12.3],[-70.0,11.5],[-68.0,10.5],[-64.5,10.4],[-62.0,10.7],[-61.0,9.0],[-60.0,8.5],[-58.0,6.8],[-55.0,6.0],[-53.0,5.5]],
    // North America (mostly beyond the horizon at this view)
    [[-58,54.5],[-61,56],[-62,58],[-64.5,60.3],[-69,58.8],[-72,62.5],[-77.5,62.5],[-82,64],[-90,63],[-95,68],[-110,68],[-125,70],[-140,70],[-156,71],[-166,68],[-165,62],[-160,59],[-152,60],[-146,61],[-137,58.5],[-131,54.5],[-125,48.5],[-124,42],[-122.5,37.5],[-118,34],[-117,32.5],[-110,23.2],[-105.5,20],[-101,17.5],[-97,16],[-92.5,14.5],[-87.5,13],[-85.5,11],[-83.8,9],[-81,8],[-79.5,9.4],[-77.5,8.5],[-81,9.2],[-83.5,10.8],[-83.5,14.5],[-85,15.9],[-88.3,15.8],[-88,18.5],[-87,21.5],[-90.3,21],[-91.5,18.6],[-94.5,18.2],[-96,19.5],[-97.4,21.5],[-97.2,26],[-94,29.6],[-89.5,29.2],[-85,29.7],[-82.7,27.5],[-81,25.2],[-80.1,26.8],[-81.2,30],[-81,32],[-79,33.6],[-76,35],[-75.9,37],[-76,38.5],[-74,40.5],[-70,41.6],[-70.5,43.2],[-67,44.6],[-65,43.7],[-61,45.3],[-60,46.2],[-64.4,48.4],[-66.5,49.2],[-60,50.2],[-57,51.5],[-55.7,53]],
]

let lakes: [Poly] = [
    [[28.0,41.6],[27.6,42.4],[28.0,43.3],[28.6,44.2],[29.7,45.2],[30.6,46.4],[31.6,46.6],[32.6,46.0],[32.5,45.4],[33.5,44.5],[34.6,44.8],[35.5,45.1],[36.5,45.3],[37.5,44.7],[38.7,44.3],[39.7,43.6],[40.9,43.0],[41.6,42.0],[41.6,41.5],[40.2,40.9],[39.0,41.0],[37.5,41.1],[36.3,41.3],[35.0,42.0],[33.5,42.0],[32.0,41.8],[31.0,41.1],[29.9,41.2],[29.0,41.2]],
    [[47.5,45.8],[49.0,46.4],[50.5,46.9],[52.0,46.8],[53.2,46.5],[53.0,45.3],[51.4,44.6],[50.3,44.4],[51.0,43.0],[52.4,42.1],[52.8,41.2],[53.0,40.0],[53.9,38.9],[53.9,37.3],[51.5,36.8],[50.0,37.4],[49.0,38.4],[48.9,39.5],[49.4,40.2],[49.6,40.6],[48.6,41.8],[47.6,42.9],[47.4,43.8],[47.0,44.8]],
]

/// Cities for the night design: lon, lat, brightness.
let cities: [[Double]] = [[55.3,25.2,1.0],[54.4,24.5,0.8],[51.5,25.3,0.7],[46.7,24.7,0.9],[39.2,21.5,0.8],[48.0,29.4,0.7],[58.4,23.6,0.6],[51.4,35.7,1.0],[44.4,33.3,0.8],[31.2,30.0,1.0],[29.9,31.2,0.7],[29.0,41.0,1.0],[32.9,39.9,0.7],[35.5,33.9,0.6],[34.8,32.1,0.7],[23.7,38.0,0.7],[12.5,41.9,0.8],[9.2,45.5,0.8],[2.35,48.85,1.0],[-0.1,51.5,1.0],[-3.7,40.4,0.8],[2.2,41.4,0.7],[-9.1,38.7,0.6],[13.4,52.5,0.8],[4.9,52.4,0.7],[4.35,50.85,0.6],[8.7,50.1,0.6],[11.6,48.1,0.6],[16.4,48.2,0.6],[21.0,52.2,0.6],[30.5,50.45,0.7],[37.6,55.75,1.0],[30.3,59.9,0.7],[18.1,59.3,0.5],[10.75,59.9,0.4],[24.9,60.2,0.4],[12.6,55.7,0.5],[26.1,44.4,0.6],[19.05,47.5,0.6],[14.4,50.1,0.5],[3.4,6.5,0.9],[-0.2,5.6,0.5],[-4.0,5.3,0.5],[-17.4,14.7,0.5],[-7.6,33.6,0.7],[3.0,36.8,0.6],[10.2,36.8,0.5],[13.2,32.9,0.4],[32.5,15.6,0.5],[38.7,9.0,0.5],[36.8,-1.3,0.6],[39.3,-6.8,0.5],[15.3,-4.3,0.6],[13.2,-8.8,0.5],[28.0,-26.2,0.9],[18.4,-33.9,0.6],[31.0,-29.9,0.5],[67.0,24.9,0.9],[72.9,19.1,1.0],[77.2,28.6,1.0],[74.3,31.5,0.8],[88.4,22.6,0.9],[80.3,13.1,0.8],[77.6,13.0,0.8],[78.5,17.4,0.8],[90.4,23.8,0.9],[69.2,41.3,0.6],[76.9,43.2,0.5],[49.9,40.4,0.6],[44.8,41.7,0.5],[44.5,40.2,0.4],[100.5,13.75,0.9],[103.8,1.35,0.8],[101.7,3.1,0.7],[106.8,-6.2,0.9],[96.2,16.8,0.5],[105.8,21.0,0.7],[106.7,10.8,0.7],[114.2,22.3,0.9],[113.3,23.1,0.9],[104.0,30.7,0.7],[116.4,39.9,0.8],[121.5,31.2,0.9],[-43.2,-22.9,0.7],[-46.6,-23.5,0.8],[-38.5,-13.0,0.4],[-34.9,-8.0,0.4],[-6.3,53.3,0.4],[-3.2,55.9,0.3],[-2.2,53.5,0.6],[7.0,51.2,0.6],[-73.9,40.7,0.8],[-71.1,42.4,0.5]]

// MARK: - Globe

struct Globe {
    var cx: CGFloat, cy: CGFloat, r: CGFloat
    var lon0 = 38.0, lat0 = 20.0

    func project(_ lon: Double, _ lat: Double) -> (CGPoint, Bool) {
        let lam = (lon - lon0) * .pi / 180, phi = lat * .pi / 180, phi0 = lat0 * .pi / 180
        var x = cos(phi) * sin(lam)
        var y = cos(phi0) * sin(phi) - sin(phi0) * cos(phi) * cos(lam)
        let cosc = sin(phi0) * sin(phi) + cos(phi0) * cos(phi) * cos(lam)
        if cosc < 0 { let n = (x * x + y * y).squareRoot(); if n > 0 { x /= n; y /= n } }
        return (CGPoint(x: cx + CGFloat(x) * r, y: cy + CGFloat(y) * r), cosc >= 0)
    }

    func path(_ poly: Poly) -> CGPath? {
        var pts: [CGPoint] = []
        var visible = false
        for i in 0..<poly.count {
            let a = poly[i], b = poly[(i + 1) % poly.count]
            let steps = max(1, Int(max(abs(b[0] - a[0]), abs(b[1] - a[1])) / 1.0))
            for s in 0..<steps {
                let t = Double(s) / Double(steps)
                let (p, v) = project(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
                pts.append(p)
                if v { visible = true }
            }
        }
        guard visible else { return nil }
        let m = CGMutablePath()
        m.addLines(between: pts)
        m.closeSubpath()
        return m
    }

    var land: CGPath {
        let m = CGMutablePath()
        for p in [africa, eurasia] + islands + lakes { if let q = path(p) { m.addPath(q) } }
        return m
    }

    var circle: CGPath { CGPath(ellipseIn: CGRect(x: cx - r, y: cy - r, width: 2 * r, height: 2 * r), transform: nil) }

    /// The region between two latitudes, as seen on the globe.
    func band(_ a: Double, _ b: Double) -> CGPath? {
        var poly: Poly = []
        for lon in stride(from: lon0 - 180, through: lon0 + 180, by: 4) { poly.append([lon, a]) }
        for lon in stride(from: lon0 + 180, through: lon0 - 180, by: -4) { poly.append([lon, b]) }
        return path(poly)
    }

    func graticule(_ ctx: CGContext, color: CGColor, width: CGFloat) {
        ctx.saveGState()
        ctx.setStrokeColor(color)
        ctx.setLineWidth(width)
        ctx.setLineCap(.round)
        func line(_ pts: [(Double, Double)]) {
            var started = false
            for (lon, lat) in pts {
                let (p, v) = project(lon, lat)
                if v { if started { ctx.addLine(to: p) } else { ctx.move(to: p); started = true } } else { started = false }
            }
            ctx.strokePath()
        }
        for lon in stride(from: -180.0, to: 180.0, by: 30.0) {
            line(stride(from: -80.0, through: 80.0, by: 2.0).map { (lon + 8, $0) })
        }
        for lat in stride(from: -60.0, through: 60.0, by: 30.0) {
            line(stride(from: -180.0, through: 180.0, by: 2.0).map { ($0, lat) })
        }
        ctx.restoreGState()
    }
}

// MARK: - Helpers

func radial(_ ctx: CGContext, _ colors: [CGColor], _ locs: [CGFloat], from c0: CGPoint, _ r0: CGFloat, to c1: CGPoint, _ r1: CGFloat, extend: Bool = true) {
    let g = CGGradient(colorsSpace: CGColorSpace(name: CGColorSpace.sRGB)!, colors: colors as CFArray, locations: locs)!
    ctx.drawRadialGradient(g, startCenter: c0, startRadius: r0, endCenter: c1, endRadius: r1,
                           options: extend ? [.drawsBeforeStartLocation, .drawsAfterEndLocation] : [])
}

func linear(_ ctx: CGContext, _ colors: [CGColor], from p0: CGPoint, to p1: CGPoint) {
    let g = CGGradient(colorsSpace: CGColorSpace(name: CGColorSpace.sRGB)!, colors: colors as CFArray, locations: nil)!
    ctx.drawLinearGradient(g, start: p0, end: p1, options: [.drawsBeforeStartLocation, .drawsAfterEndLocation])
}

let tileRect = CGRect(x: 100, y: 100, width: 824, height: 824)
var tilePath: CGPath { CGPath(roundedRect: tileRect, cornerWidth: 185, cornerHeight: 185, transform: nil) }

func tile(_ ctx: CGContext, top: UInt32, bottom: UInt32, line: UInt32) {
    ctx.saveGState()
    ctx.setShadow(offset: CGSize(width: 0, height: -10), blur: 24, color: col(0x000000, 0.22))
    ctx.addPath(tilePath); ctx.setFillColor(col(bottom)); ctx.fillPath()
    ctx.restoreGState()
    ctx.saveGState()
    ctx.addPath(tilePath); ctx.clip()
    linear(ctx, [col(top), col(bottom)], from: CGPoint(x: 512, y: 924), to: CGPoint(x: 512, y: 100))
    ctx.restoreGState()
    ctx.saveGState()
    ctx.addPath(tilePath); ctx.setStrokeColor(col(line)); ctx.setLineWidth(4); ctx.strokePath()
    ctx.restoreGState()
}

func clip(_ ctx: CGContext, _ p: CGPath, evenOdd: Bool = false) {
    ctx.addPath(p)
    if evenOdd { ctx.clip(using: .evenOdd) } else { ctx.clip() }
}

/// Soft light from the top left and a darker edge: makes a flat disc read as a sphere.
func sphereShade(_ ctx: CGContext, _ g: Globe, light: CGFloat = 0.28, dark: CGFloat = 0.42) {
    ctx.saveGState(); clip(ctx, g.circle)
    let c = CGPoint(x: g.cx - g.r * 0.35, y: g.cy + g.r * 0.4)
    radial(ctx, [col(0xffffff, light), col(0xffffff, 0), col(0x000000, 0), col(0x000000, dark)], [0, 0.35, 0.62, 1],
           from: c, 0, to: CGPoint(x: g.cx, y: g.cy), g.r * 1.02)
    ctx.restoreGState()
}

func atmosphere(_ ctx: CGContext, _ g: Globe, _ colour: UInt32, _ alpha: CGFloat, width: CGFloat = 0.07) {
    ctx.saveGState()
    radial(ctx, [col(colour, alpha), col(colour, 0)], [0, 1], from: CGPoint(x: g.cx, y: g.cy), g.r * 0.98,
           to: CGPoint(x: g.cx, y: g.cy), g.r * (1 + width), extend: false)
    ctx.restoreGState()
    // inner haze at the rim
    ctx.saveGState(); clip(ctx, g.circle)
    radial(ctx, [col(colour, 0), col(colour, alpha * 0.8)], [0, 1], from: CGPoint(x: g.cx, y: g.cy), g.r * 0.82,
           to: CGPoint(x: g.cx, y: g.cy), g.r, extend: false)
    ctx.restoreGState()
}

func star(_ cx: CGFloat, _ cy: CGFloat, _ R: CGFloat, _ r: CGFloat) -> CGPath {
    let m = CGMutablePath()
    for i in 0..<10 {
        let a = CGFloat.pi / 2 + CGFloat(i) * .pi / 5
        let rr = i % 2 == 0 ? R : r
        let p = CGPoint(x: cx + cos(a) * rr, y: cy + sin(a) * rr)
        if i == 0 { m.move(to: p) } else { m.addLine(to: p) }
    }
    m.closeSubpath()
    return m
}

func drop(_ ctx: CGContext, _ g: Globe, alpha: CGFloat = 0.22) {
    ctx.saveGState()
    ctx.setShadow(offset: CGSize(width: 0, height: -g.r * 0.06), blur: g.r * 0.12, color: col(0x000000, alpha))
    ctx.addPath(g.circle); ctx.setFillColor(col(0x000000, 1)); ctx.fillPath()
    ctx.restoreGState()
}

/// Colours land by latitude, blending smoothly: snow, forest, farmland, desert, savanna, tropics.
let climate: [(Double, UInt32)] = [(90, 0xf2f5f6), (68, 0xe6ecec), (62, 0x6f8f5d), (52, 0x5e8a52), (42, 0x84a964), (34, 0xbdb07a),
                                   (27, 0xdcc48f), (18, 0xd8bd84), (12, 0xaaa866), (6, 0x5f9548), (-5, 0x4c8a40), (-14, 0x8fa35e),
                                   (-24, 0xb5ab70), (-32, 0x8aa863), (-90, 0x7ea35f)]

func mix(_ a: UInt32, _ b: UInt32, _ t: Double) -> CGColor {
    func ch(_ v: UInt32, _ s: UInt32) -> Double { Double((v >> s) & 0xff) / 255 }
    let r = ch(a, 16) + (ch(b, 16) - ch(a, 16)) * t, g = ch(a, 8) + (ch(b, 8) - ch(a, 8)) * t, bl = ch(a, 0) + (ch(b, 0) - ch(a, 0)) * t
    return CGColor(srgbRed: r, green: g, blue: bl, alpha: 1)
}

func climateColour(_ lat: Double) -> CGColor {
    for i in 0..<(climate.count - 1) where lat <= climate[i].0 && lat >= climate[i + 1].0 {
        let t = (climate[i].0 - lat) / (climate[i].0 - climate[i + 1].0)
        return mix(climate[i].1, climate[i + 1].1, t)
    }
    return col(climate.last!.1)
}

func paintLand(_ ctx: CGContext, _ g: Globe) {
    ctx.saveGState()
    clip(ctx, g.circle)
    clip(ctx, g.land, evenOdd: true)
    for lat in stride(from: -90.0, to: 90.0, by: 1.5) {
        if let p = g.band(lat, lat + 1.9) { ctx.addPath(p); ctx.setFillColor(climateColour(lat + 0.75)); ctx.fillPath() }
    }
    ctx.restoreGState()
}

func fillLand(_ ctx: CGContext, _ g: Globe, _ c: CGColor) {
    ctx.saveGState(); clip(ctx, g.circle)
    ctx.addPath(g.land); ctx.setFillColor(c); ctx.fillPath(using: .evenOdd)
    ctx.restoreGState()
}

// MARK: - Designs

func blueMarble(_ ctx: CGContext) {
    tile(ctx, top: 0xffffff, bottom: 0xe8ebee, line: 0xd3d8dd)
    let g = Globe(cx: 512, cy: 512, r: 330)
    drop(ctx, g)
    ctx.saveGState(); clip(ctx, g.circle)
    radial(ctx, [col(0x6db3e8), col(0x2d6fae), col(0x153f6f)], [0, 0.55, 1], from: CGPoint(x: 430, y: 600), 0, to: CGPoint(x: 512, y: 512), 330)
    ctx.restoreGState()
    paintLand(ctx, g)
    sphereShade(ctx, g)
    atmosphere(ctx, g, 0x9fd3ff, 0.45)
}

func nourGrey(_ ctx: CGContext) {
    tile(ctx, top: 0xffffff, bottom: 0xe8ebee, line: 0xd3d8dd)
    let g = Globe(cx: 512, cy: 512, r: 320)
    drop(ctx, g, alpha: 0.18)
    ctx.saveGState(); clip(ctx, g.circle)
    radial(ctx, [col(0xb7bdc3), col(0x8f959b), col(0x6b727a)], [0, 0.6, 1], from: CGPoint(x: 420, y: 610), 0, to: CGPoint(x: 512, y: 512), 320)
    ctx.restoreGState()
    ctx.saveGState(); clip(ctx, g.circle); g.graticule(ctx, color: col(0xffffff, 0.22), width: 3); ctx.restoreGState()
    fillLand(ctx, g, col(0xffffff, 0.96))
    sphereShade(ctx, g, light: 0.22, dark: 0.25)
}

func nightLights(_ ctx: CGContext) {
    tile(ctx, top: 0x1d2d47, bottom: 0x070c16, line: 0x2b3b55)
    ctx.saveGState(); clip(ctx, tilePath)
    var seed: UInt64 = 7
    for _ in 0..<70 {
        seed = seed &* 6364136223846793005 &+ 1442695040888963407
        let x = 120 + CGFloat(seed % 784), y = 120 + CGFloat((seed >> 20) % 784)
        let s = 1.2 + CGFloat((seed >> 40) % 30) / 10
        ctx.setFillColor(col(0xffffff, 0.25 + CGFloat((seed >> 50) % 50) / 100))
        ctx.fillEllipse(in: CGRect(x: x, y: y, width: s, height: s))
    }
    ctx.restoreGState()
    let g = Globe(cx: 512, cy: 500, r: 315)
    atmosphere(ctx, g, 0x3d8bff, 0.75, width: 0.10)
    ctx.saveGState(); clip(ctx, g.circle)
    radial(ctx, [col(0x16304f), col(0x0a1830), col(0x040a15)], [0, 0.6, 1], from: CGPoint(x: 600, y: 600), 0, to: CGPoint(x: 512, y: 500), 315)
    ctx.restoreGState()
    fillLand(ctx, g, col(0x1d3450))
    // city lights
    ctx.saveGState(); clip(ctx, g.circle)
    for cdat in cities {
        let (p, v) = g.project(cdat[0], cdat[1])
        guard v else { continue }
        let b = CGFloat(cdat[2])
        radial(ctx, [col(0xffd27a, 0.55 * b), col(0xffb347, 0)], [0, 1], from: p, 0, to: p, 6 + 16 * b, extend: false)
        ctx.setFillColor(col(0xfff1c9, 0.95)); ctx.fillEllipse(in: CGRect(x: p.x - 2.2 * b, y: p.y - 2.2 * b, width: 4.4 * b, height: 4.4 * b))
    }
    ctx.restoreGState()
    // first light of sunrise on the right edge
    ctx.saveGState(); clip(ctx, g.circle)
    radial(ctx, [col(0x000000, 0), col(0x7fc3ff, 0.0), col(0x9fd6ff, 0.55)], [0, 0.86, 1], from: CGPoint(x: 360, y: 470), 0, to: CGPoint(x: 512, y: 500), 330, extend: false)
    ctx.restoreGState()
}

func deskGlobe(_ ctx: CGContext) {
    tile(ctx, top: 0xffffff, bottom: 0xe8ebee, line: 0xd3d8dd)
    // stand
    ctx.saveGState()
    let base = CGRect(x: 512 - 170, y: 190, width: 340, height: 70)
    ctx.setShadow(offset: CGSize(width: 0, height: -6), blur: 14, color: col(0x000000, 0.2))
    ctx.addEllipse(in: base); ctx.setFillColor(col(0x82888e)); ctx.fillPath()
    ctx.restoreGState()
    ctx.saveGState(); ctx.addEllipse(in: base.insetBy(dx: 4, dy: 4)); ctx.clip()
    linear(ctx, [col(0xd3d8dd), col(0x8f959b)], from: CGPoint(x: 512, y: 260), to: CGPoint(x: 512, y: 190)); ctx.restoreGState()
    ctx.saveGState()
    let neck = CGPath(roundedRect: CGRect(x: 496, y: 222, width: 32, height: 110), cornerWidth: 12, cornerHeight: 12, transform: nil)
    ctx.addPath(neck); ctx.clip()
    linear(ctx, [col(0xb7bdc3), col(0xe8ebee), col(0x82888e)], from: CGPoint(x: 496, y: 0), to: CGPoint(x: 528, y: 0))
    ctx.restoreGState()

    let g = Globe(cx: 512, cy: 585, r: 255, lon0: 38, lat0: 12)
    // tilt the whole globe like a real desk globe
    ctx.saveGState()
    ctx.translateBy(x: g.cx, y: g.cy); ctx.rotate(by: -23.5 * .pi / 180); ctx.translateBy(x: -g.cx, y: -g.cy)
    ctx.saveGState(); clip(ctx, g.circle)
    radial(ctx, [col(0xa9d0dc), col(0x6fa6bb), col(0x3f7790)], [0, 0.6, 1], from: CGPoint(x: 450, y: 650), 0, to: CGPoint(x: 512, y: 585), 255)
    g.graticule(ctx, color: col(0xffffff, 0.30), width: 2)
    ctx.restoreGState()
    fillLand(ctx, g, col(0xeadfb8))
    ctx.saveGState(); clip(ctx, g.circle); ctx.addPath(g.land); ctx.setStrokeColor(col(0xb39f6c, 0.8)); ctx.setLineWidth(2); ctx.strokePath(); ctx.restoreGState()
    sphereShade(ctx, g, light: 0.3, dark: 0.35)
    // meridian ring and axis pins
    let ringR: CGFloat = 287
    ctx.setLineCap(.round)
    ctx.setStrokeColor(col(0x868c92)); ctx.setLineWidth(26)
    ctx.addArc(center: CGPoint(x: g.cx, y: g.cy), radius: ringR, startAngle: -.pi / 2 - 0.05, endAngle: .pi / 2 + 0.05, clockwise: false); ctx.strokePath()
    ctx.setStrokeColor(col(0xd3d8dd)); ctx.setLineWidth(12)
    ctx.addArc(center: CGPoint(x: g.cx, y: g.cy), radius: ringR + 3, startAngle: -.pi / 2, endAngle: .pi / 2, clockwise: false); ctx.strokePath()
    for y in [g.cy + ringR, g.cy - ringR] {
        ctx.setFillColor(col(0x6b727a)); ctx.fillEllipse(in: CGRect(x: g.cx - 15, y: y - 15, width: 30, height: 30))
        ctx.setFillColor(col(0xe8ebee)); ctx.fillEllipse(in: CGRect(x: g.cx - 7, y: y - 3, width: 12, height: 12))
    }
    ctx.restoreGState()
}

func orbitStar(_ ctx: CGContext) {
    tile(ctx, top: 0xa4aab0, bottom: 0x7a8086, line: 0x868c92)
    let g = Globe(cx: 512, cy: 520, r: 255)
    let ring = CGRect(x: 512 - 400, y: 520 - 112, width: 800, height: 224)
    let rot = -18 * CGFloat.pi / 180
    func ringPath() -> CGPath {
        var t = CGAffineTransform(translationX: 512, y: 520).rotated(by: rot).translatedBy(x: -512, y: -520)
        return CGPath(ellipseIn: ring, transform: &t)
    }
    // back half of the ring
    ctx.saveGState()
    ctx.addPath(ringPath()); ctx.setStrokeColor(col(0xffffff, 0.55)); ctx.setLineWidth(12); ctx.strokePath()
    ctx.restoreGState()
    drop(ctx, g, alpha: 0.25)
    ctx.saveGState(); clip(ctx, g.circle)
    radial(ctx, [col(0xffffff), col(0xeef0f2), col(0xc4c9ce)], [0, 0.6, 1], from: CGPoint(x: 430, y: 610), 0, to: CGPoint(x: 512, y: 520), 255)
    ctx.restoreGState()
    fillLand(ctx, g, col(0x8f959b))
    sphereShade(ctx, g, light: 0.15, dark: 0.22)
    // front half of the ring: only the part below the globe's centre line
    ctx.saveGState()
    var t = CGAffineTransform(translationX: 512, y: 520).rotated(by: rot).translatedBy(x: -512, y: -520)
    ctx.addPath(CGPath(rect: CGRect(x: 0, y: 0, width: 1024, height: 520), transform: &t)); ctx.clip()
    ctx.addPath(ringPath()); ctx.setStrokeColor(col(0xffffff)); ctx.setLineWidth(14); ctx.strokePath()
    ctx.restoreGState()
    // the star riding the ring
    let sp = CGPoint(x: 512 + 330 * cos(-0.55), y: 520 + 100 * sin(-0.55)).applying(t)
    ctx.saveGState()
    ctx.setShadow(offset: CGSize(width: 0, height: -4), blur: 10, color: col(0x000000, 0.25))
    ctx.setFillColor(col(0xffffff)); ctx.fillEllipse(in: CGRect(x: sp.x - 64, y: sp.y - 64, width: 128, height: 128))
    ctx.restoreGState()
    ctx.addPath(star(sp.x, sp.y - 3, 44, 19)); ctx.setFillColor(col(0x8f959b)); ctx.fillPath()
}

func globeFolder(_ ctx: CGContext) {
    tile(ctx, top: 0xffffff, bottom: 0xe8ebee, line: 0xd3d8dd)
    // folder back with tab
    let back = CGMutablePath()
    back.move(to: CGPoint(x: 236, y: 300))
    back.addLine(to: CGPoint(x: 236, y: 690))
    back.addArc(center: CGPoint(x: 276, y: 690), radius: 40, startAngle: .pi, endAngle: .pi / 2, clockwise: true)
    back.addLine(to: CGPoint(x: 432, y: 730))
    back.addCurve(to: CGPoint(x: 484, y: 696), control1: CGPoint(x: 458, y: 730), control2: CGPoint(x: 466, y: 712))
    back.addLine(to: CGPoint(x: 748, y: 696))
    back.addArc(center: CGPoint(x: 748, y: 656), radius: 40, startAngle: .pi / 2, endAngle: 0, clockwise: true)
    back.addLine(to: CGPoint(x: 788, y: 300))
    back.closeSubpath()
    ctx.addPath(back); ctx.setFillColor(col(0x82888e)); ctx.fillPath()
    // the world sitting inside
    let g = Globe(cx: 512, cy: 560, r: 215)
    ctx.saveGState(); clip(ctx, g.circle)
    radial(ctx, [col(0x6db3e8), col(0x2d6fae), col(0x153f6f)], [0, 0.55, 1], from: CGPoint(x: 450, y: 640), 0, to: CGPoint(x: 512, y: 560), 215)
    ctx.restoreGState()
    paintLand(ctx, g)
    sphereShade(ctx, g)
    // folder front
    let front = CGPath(roundedRect: CGRect(x: 236, y: 268, width: 552, height: 300), cornerWidth: 44, cornerHeight: 44, transform: nil)
    ctx.saveGState()
    ctx.setShadow(offset: CGSize(width: 0, height: 6), blur: 18, color: col(0x000000, 0.25))
    ctx.addPath(front); ctx.setFillColor(col(0x8f959b)); ctx.fillPath()
    ctx.restoreGState()
    ctx.saveGState(); ctx.addPath(front); ctx.clip()
    linear(ctx, [col(0xa4aab0), col(0x8f959b)], from: CGPoint(x: 512, y: 568), to: CGPoint(x: 512, y: 268))
    ctx.restoreGState()
    let c = CGPoint(x: 512, y: 410)
    ctx.setFillColor(col(0xffffff)); ctx.fillEllipse(in: CGRect(x: c.x - 70, y: c.y - 70, width: 140, height: 140))
    ctx.addPath(star(c.x, c.y - 3, 46, 20)); ctx.setFillColor(col(0x8f959b)); ctx.fillPath()
}

let designs: [(String, String, String, (CGContext) -> Void)] = [
    ("A", "Blue Marble", "Real colours, calm white tile", blueMarble),
    ("B", "Nour Grey", "Your grey family, white land", nourGrey),
    ("C", "Night Lights", "Cities glowing, Dubai to London", nightLights),
    ("D", "Desk Globe", "An architect's globe on a stand", deskGlobe),
    ("E", "Orbit Star", "White Earth, a favourite star in orbit", orbitStar),
    ("F", "World in a Folder", "The globe inside your files", globeFolder),
]

func render(_ draw: (CGContext) -> Void, _ px: Int) -> NSBitmapImageRep {
    let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: px, pixelsHigh: px, bitsPerSample: 8, samplesPerPixel: 4,
                               hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
    let ctx = NSGraphicsContext.current!.cgContext
    ctx.setShouldAntialias(true)
    ctx.interpolationQuality = .high
    ctx.scaleBy(x: CGFloat(px) / 1024, y: CGFloat(px) / 1024)
    draw(ctx)
    NSGraphicsContext.restoreGraphicsState()
    return rep
}

func image(_ rep: NSBitmapImageRep) -> NSImage {
    let i = NSImage(size: NSSize(width: rep.pixelsWide, height: rep.pixelsHigh))
    i.addRepresentation(rep)
    return i
}

func sheet(_ out: String) {
    let W = 1950, H = 1520
    let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: W, pixelsHigh: H, bitsPerSample: 8, samplesPerPixel: 4,
                               hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
    NSColor(srgbRed: 0xf1 / 255, green: 0xf3 / 255, blue: 0xf5 / 255, alpha: 1).setFill()
    NSRect(x: 0, y: 0, width: W, height: H).fill()
    let muted = NSColor(srgbRed: 0x6b / 255, green: 0x72 / 255, blue: 0x7a / 255, alpha: 1)
    let text = NSColor(srgbRed: 0x2a / 255, green: 0x2f / 255, blue: 0x35 / 255, alpha: 1)
    let eyebrow: [NSAttributedString.Key: Any] = [.font: NSFont.systemFont(ofSize: 17, weight: .semibold), .foregroundColor: muted, .kern: 4.0]
    NSAttributedString(string: "NOUR FILES  /  APP ICON", attributes: eyebrow).draw(at: NSPoint(x: 70, y: H - 75))
    NSAttributedString(string: "Pick the Earth that feels yours.", attributes: [.font: NSFont(name: "Georgia", size: 46)!, .foregroundColor: text])
        .draw(at: NSPoint(x: 68, y: H - 140))
    for (i, d) in designs.enumerated() {
        let colI = i % 3, rowI = i / 3
        let x = 70 + CGFloat(colI) * 625, y = CGFloat(H) - 200 - CGFloat(rowI + 1) * 655
        let card = NSBezierPath(roundedRect: NSRect(x: x, y: y, width: 595, height: 625), xRadius: 26, yRadius: 26)
        NSColor.white.setFill(); card.fill()
        NSColor(srgbRed: 0xd3 / 255, green: 0xd8 / 255, blue: 0xdd / 255, alpha: 1).setStroke(); card.lineWidth = 1.5; card.stroke()
        image(render(d.3, 860)).draw(in: NSRect(x: x + 20, y: y + 140, width: 470, height: 470))
        // Dock-size previews
        image(render(d.3, 256)).draw(in: NSRect(x: x + 500, y: y + 440, width: 76, height: 76))
        image(render(d.3, 128)).draw(in: NSRect(x: x + 515, y: y + 370, width: 44, height: 44))
        image(render(d.3, 64)).draw(in: NSRect(x: x + 524, y: y + 324, width: 26, height: 26))
        NSAttributedString(string: "\(d.0)   \(d.1)", attributes: [.font: NSFont(name: "Georgia", size: 34)!, .foregroundColor: text])
            .draw(at: NSPoint(x: x + 34, y: y + 80))
        NSAttributedString(string: d.2, attributes: [.font: NSFont.systemFont(ofSize: 19), .foregroundColor: muted])
            .draw(at: NSPoint(x: x + 36, y: y + 44))
    }
    NSGraphicsContext.restoreGraphicsState()
    try! rep.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: out))
    print("sheet written: \(out)")
}

func iconset(_ letter: String, _ out: String) {
    guard let d = designs.first(where: { $0.0 == letter.uppercased() }) else { print("unknown design \(letter)"); exit(1) }
    try? FileManager.default.createDirectory(atPath: out, withIntermediateDirectories: true)
    for (name, px) in [("16x16", 16), ("16x16@2x", 32), ("32x32", 32), ("32x32@2x", 64), ("128x128", 128), ("128x128@2x", 256),
                       ("256x256", 256), ("256x256@2x", 512), ("512x512", 512), ("512x512@2x", 1024)] {
        try! render(d.3, px).representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: "\(out)/icon_\(name).png"))
    }
    print("iconset \(d.1) written")
}

let args = CommandLine.arguments
if args.count >= 3 && args[1] == "sheet" { sheet(args[2]) }
else if args.count >= 4 && args[1] == "iconset" { iconset(args[2], args[3]) }
else { print("usage: globe-icons.swift sheet <out.png> | iconset <A-F> <out.iconset>") }
