# Copyright (c) 2021 PaddlePaddle Authors. All Rights Reserved.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
from pathlib import Path

from fastapi import HTTPException

from config import settings
from services.task_manager import task_manager
import os
from tqdm import tqdm
import cv2
import numpy as np
from .preprocess import decode_image
from .mot_utils import argsparser, Timer, get_current_memory_mb
from .det_infer import Detector, get_test_images, print_arguments, bench_log, PredictConfig
from matplotlib.widgets import Button
import tkinter as tk
from tkinter import Button, Label, PhotoImage
from PIL import Image, ImageTk
from tkinter import Canvas, Scrollbar
from collections import defaultdict
from tkinter import Label, Button, StringVar, OptionMenu
# import websockets
import asyncio
import base64
import json
# add python path
import sys
parent_path = os.path.abspath(os.path.join(__file__, *(['..'] * 2)))
sys.path.insert(0, parent_path)

from mot import JDETracker
from mot.utils import MOTTimer, write_mot_results, flow_statistic
from mot.visualize import plot_tracking, plot_tracking_dict
from models.base import SessionLocal
from crud.need_annotation_crud import create_annotation
from crud.task_crud import get_task
# Global dictionary
MOT_JDE_SUPPORT_MODELS = {
    'JDE',
    'FairMOT',
}


class JDE_Detector(Detector):
    """
    Args:
        model_dir (str): root path of model.pdiparams, model.pdmodel and infer_cfg.yml
        device (str): Choose the device you want to run, it can be: CPU/GPU/XPU/NPU, default is CPU
        run_mode (str): mode of running(paddle/trt_fp32/trt_fp16)
        batch_size (int): size of pre batch in inference
        trt_min_shape (int): min shape for dynamic shape in trt
        trt_max_shape (int): max shape for dynamic shape in trt
        trt_opt_shape (int): opt shape for dynamic shape in trt
        trt_calib_mode (bool): If the model is produced by TRT offline quantitative
            calibration, trt_calib_mode need to set True
        cpu_threads (int): cpu threads
        enable_mkldnn (bool): whether to open MKLDNN
        output_dir (string): The path of output, default as 'output'
        threshold (float): Score threshold of the detected bbox, default as 0.5
        save_images (bool): Whether to save visualization image results, default as False
        save_mot_txts (bool): Whether to save tracking results (txt), default as False
        draw_center_traj (bool): Whether drawing the trajectory of center, default as False
        secs_interval (int): The seconds interval to count after tracking, default as 10
        skip_frame_num (int): Skip frame num to get faster MOT results, default as -1
        do_entrance_counting(bool): Whether counting the numbers of identifiers entering
            or getting out from the entrance, default as False，only support single class
            counting in MOT.
        do_break_in_counting(bool): Whether counting the numbers of identifiers break in
            the area, default as False，only support single class counting in MOT,
            and the video should be taken by a static camera.
        region_type (str): Area type for entrance counting or break in counting, 'horizontal'
            and 'vertical' used when do entrance counting. 'custom' used when do break in counting.
            Note that only support single-class MOT, and the video should be taken by a static camera.
        region_polygon (list): Clockwise point coords (x0,y0,x1,y1...) of polygon of area when
            do_break_in_counting. Note that only support single-class MOT and
            the video should be taken by a static camera.
    """

    def __init__(self,
                 model_dir,
                 tracker_config=None,
                 device='CPU',
                 run_mode='paddle',
                 batch_size=1,
                 trt_min_shape=1,
                 trt_max_shape=1088,
                 trt_opt_shape=608,
                 trt_calib_mode=False,
                 cpu_threads=1,
                 enable_mkldnn=False,
                 output_dir='output',
                 threshold=0.5,
                 save_images=False,
                 save_mot_txts=False,
                 draw_center_traj=False,
                 secs_interval=10,
                 skip_frame_num=-1,
                 do_entrance_counting=False,
                 do_break_in_counting=False,
                 region_type='horizontal',
                 region_polygon=[],
                 if_mark=False,
                 task_id=None):
        super(JDE_Detector, self).__init__(
            model_dir=model_dir,
            device=device,
            run_mode=run_mode,
            batch_size=batch_size,
            trt_min_shape=trt_min_shape,
            trt_max_shape=trt_max_shape,
            trt_opt_shape=trt_opt_shape,
            trt_calib_mode=trt_calib_mode,
            cpu_threads=cpu_threads,
            enable_mkldnn=enable_mkldnn,
            output_dir=output_dir,
            threshold=threshold,
        )
        self.save_images = save_images
        self.save_mot_txts = save_mot_txts
        self.draw_center_traj = draw_center_traj
        self.secs_interval = secs_interval
        self.skip_frame_num = skip_frame_num
        self.do_entrance_counting = do_entrance_counting
        self.do_break_in_counting = do_break_in_counting
        self.region_type = region_type
        self.region_polygon = region_polygon
        self.if_mark = if_mark
        self.task_id = task_id
        self.imgs_storage_path = settings.result_path("imgs", task_id)
        self.data_storage_path = settings.result_path("data", task_id)

        if self.region_type == 'custom':
            assert len(
                self.region_polygon
            ) > 6, 'region_type is custom, region_polygon should be at least 3 pairs of point coords.'

        assert batch_size == 1, "MOT model only supports batch_size=1."
        self.det_times = Timer(with_tracker=True)
        self.num_classes = len(self.pred_config.labels)
        if self.skip_frame_num > 1:
            self.previous_det_result = None

        # tracker config
        assert self.pred_config.tracker, "The exported JDE Detector model should have tracker."
        cfg = self.pred_config.tracker
        min_box_area = cfg.get('min_box_area', 0.0)
        vertical_ratio = cfg.get('vertical_ratio', 0.0)
        conf_thres = cfg.get('conf_thres', 0.0)
        tracked_thresh = cfg.get('tracked_thresh', 0.7)
        metric_type = cfg.get('metric_type', 'euclidean')

        self.tracker = JDETracker(
            num_classes=self.num_classes,
            min_box_area=min_box_area,
            vertical_ratio=vertical_ratio,
            conf_thres=conf_thres,
            tracked_thresh=tracked_thresh,
            metric_type=metric_type)

        self.history = {}  # 保存历史角色的信息：{trackID: (first_frame, first_image)}
        self.track_mapping = {}  # 保存trackID的映射关系：{new_trackID: mapped_trackID}
        self.ignored_tracks = set()  # 保存被抛弃的trackID

        # sql
        self.db = SessionLocal()


    def postprocess(self, inputs, result):
        # postprocess output of predictor
        np_boxes = result['pred_dets']
        if np_boxes.shape[0] <= 0:
            print('[WARNNING] No object detected.')
            result = {'pred_dets': np.zeros([0, 6]), 'pred_embs': None}
        result = {k: v for k, v in result.items() if v is not None}
        return result

    def tracking(self, det_results):
        pred_dets = det_results['pred_dets']  # cls_id, score, x0, y0, x1, y1
        pred_embs = det_results['pred_embs']
        online_targets_dict = self.tracker.update(pred_dets, pred_embs)

        online_tlwhs = defaultdict(list)
        online_scores = defaultdict(list)
        online_ids = defaultdict(list)
        for cls_id in range(self.num_classes):
            online_targets = online_targets_dict[cls_id]
            for t in online_targets:
                tlwh = t.tlwh
                tid = t.track_id
                tscore = t.score
                if tlwh[2] * tlwh[3] <= self.tracker.min_box_area: continue
                if self.tracker.vertical_ratio > 0 and tlwh[2] / tlwh[
                        3] > self.tracker.vertical_ratio:
                    continue
                online_tlwhs[cls_id].append(tlwh)
                online_ids[cls_id].append(tid)
                online_scores[cls_id].append(tscore)
        return online_tlwhs, online_scores, online_ids

    def predict(self, repeats=1):
        '''
        Args:
            repeats (int): repeats number for prediction
        Returns:
            result (dict): include 'pred_dets': np.ndarray: shape:[N,6], N: number of box,
                            matix element:[class, score, x_min, y_min, x_max, y_max]
                            FairMOT(JDE)'s result include 'pred_embs': np.ndarray:
                            shape: [N, 128]
        '''
        # model prediction
        np_pred_dets, np_pred_embs = None, None
        for i in range(repeats):
            self.predictor.run()
            output_names = self.predictor.get_output_names()
            boxes_tensor = self.predictor.get_output_handle(output_names[0])
            np_pred_dets = boxes_tensor.copy_to_cpu()
            embs_tensor = self.predictor.get_output_handle(output_names[1])
            np_pred_embs = embs_tensor.copy_to_cpu()

        result = dict(pred_dets=np_pred_dets, pred_embs=np_pred_embs)
        return result

    def predict_image(self,
                      image_list,
                      run_benchmark=False,
                      repeats=1,
                      visual=True,
                      seq_name=None,
                      reuse_det_result=False):
        mot_results = []
        num_classes = self.num_classes
        image_list.sort()
        ids2names = self.pred_config.labels
        data_type = 'mcmot' if num_classes > 1 else 'mot'
        for frame_id, img_file in enumerate(image_list):
            batch_image_list = [img_file]  # bs=1 in MOT model
            if run_benchmark:
                # preprocess
                inputs = self.preprocess(batch_image_list)  # warmup
                self.det_times.preprocess_time_s.start()
                inputs = self.preprocess(batch_image_list)
                self.det_times.preprocess_time_s.end()

                # model prediction
                result_warmup = self.predict(repeats=repeats)  # warmup
                self.det_times.inference_time_s.start()
                result = self.predict(repeats=repeats)
                self.det_times.inference_time_s.end(repeats=repeats)

                # postprocess
                result_warmup = self.postprocess(inputs, result)  # warmup
                self.det_times.postprocess_time_s.start()
                det_result = self.postprocess(inputs, result)
                self.det_times.postprocess_time_s.end()

                # tracking
                result_warmup = self.tracking(det_result)
                self.det_times.tracking_time_s.start()
                online_tlwhs, online_scores, online_ids = self.tracking(
                    det_result)
                self.det_times.tracking_time_s.end()
                self.det_times.img_num += 1

                cm, gm, gu = get_current_memory_mb()
                self.cpu_mem += cm
                self.gpu_mem += gm
                self.gpu_util += gu

            else:
                self.det_times.preprocess_time_s.start()
                if not reuse_det_result:
                    inputs = self.preprocess(batch_image_list)
                self.det_times.preprocess_time_s.end()

                self.det_times.inference_time_s.start()
                if not reuse_det_result:
                    result = self.predict()
                self.det_times.inference_time_s.end()

                self.det_times.postprocess_time_s.start()
                if not reuse_det_result:
                    det_result = self.postprocess(inputs, result)
                    self.previous_det_result = det_result
                else:
                    assert self.previous_det_result is not None
                    det_result = self.previous_det_result
                self.det_times.postprocess_time_s.end()

                # tracking process
                self.det_times.tracking_time_s.start()
                online_tlwhs, online_scores, online_ids = self.tracking(
                    det_result)
                self.det_times.tracking_time_s.end()
                self.det_times.img_num += 1

            if visual:
                if len(image_list) > 1 and frame_id % 10 == 0:
                    print('Tracking frame {}'.format(frame_id))
                frame, _ = decode_image(img_file, {})

                im = plot_tracking_dict(
                    frame,
                    num_classes,
                    online_tlwhs,
                    online_ids,
                    online_scores,
                    frame_id=frame_id,
                    ids2names=ids2names)
                if seq_name is None:
                    seq_name = image_list[0].split('/')[-2]
                save_dir = os.path.join(self.output_dir, seq_name)
                if not os.path.exists(save_dir):
                    os.makedirs(save_dir)
                cv2.imwrite(
                    os.path.join(save_dir, '{:05d}.jpg'.format(frame_id)), im)

            mot_results.append([online_tlwhs, online_scores, online_ids])
        return mot_results


    def classify_historical_roles(self, history):
        """
        对所有历史人物进行分类，生成一个字典存储 track_id 对应的角色。

        Args:
            history (dict): 历史人物信息，格式为 {track_id: (first_frame, first_image)}。

        Returns:
            dict: 存储 track_id 对应的角色，格式为 {track_id: role}。
        """
        role_dict = {}  # 存储 track_id 对应的角色
        roles = ["Red Player", "Red Goalkeeper", "Blue Player", "Blue Goalkeeper", "Referee", "Other"]  # 角色类别
        red_player=3
        blue_player=3
        Red_Goalkeeper = 1
        Blue_Goalkeeper = 1
        Referee = 2

        # # 创建主窗口
        # root = tk.Tk()
        # root.title("历史人物分类")
        #
        # # 创建画布和滚动条
        # canvas = tk.Canvas(root)
        # canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        #
        # # 添加垂直滚动条
        # v_scrollbar = tk.Scrollbar(root, orient=tk.VERTICAL, command=canvas.yview)
        # v_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        # canvas.configure(yscrollcommand=v_scrollbar.set)
        #
        # # 创建内部框架以放置内容
        # inner_frame = tk.Frame(canvas)
        # canvas.create_window((0, 0), window=inner_frame, anchor="nw")

        # 显示历史图像的切片和分类选项
        for i, (track_id, (first_frame, image)) in enumerate(history.items(), start=0):
            if image is None or image.size == 0:
                print(f"Warning: History TrackID {track_id} has an empty image. Skipping display.")
                continue
            #
            # # 将图像转换为Tkinter可显示的格式
            # image_pil = Image.fromarray(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))
            # image_tk = ImageTk.PhotoImage(image_pil)
            #
            # # 显示图像切片
            # label_image = Label(inner_frame, image=image_tk)
            # label_image.grid(row=i, column=0, padx=10, pady=10)
            # label_image.image = image_tk  # 保持引用，避免被垃圾回收
            #
            # # 显示 track_id 和第一帧信息
            # label_info = Label(inner_frame, text=f"TrackID: {track_id} (Frame {first_frame})")
            # label_info.grid(row=i, column=1, padx=10, pady=10)
            #
            # # 创建角色选择的下拉菜单
            # role_var = StringVar(root)
            # role_var.set(roles[0])  # 默认选择第一个角色
            # role_menu = OptionMenu(inner_frame, role_var, *roles)
            # role_menu.grid(row=i, column=2, padx=10, pady=10)

            # 将 track_id 和 role_var 关联起来
            if red_player >0:
                role_dict[track_id] = roles[0]
                red_player-=1
            elif blue_player >0:
                role_dict[track_id] = roles[2]
                blue_player-=1
            elif Referee >0:
                role_dict[track_id] = roles[4]
                Referee-=1
            elif Blue_Goalkeeper>0:
                role_dict[track_id] = roles[3]
                Blue_Goalkeeper-=1
            elif Red_Goalkeeper>0:
                role_dict[track_id] = roles[1]
                Red_Goalkeeper-=1
            else :
                role_dict[track_id] = roles[0]





        # # 更新内部框架的大小
        # inner_frame.update_idletasks()
        # canvas.configure(scrollregion=canvas.bbox("all"))
        #
        # # 添加确认按钮
        # def confirm_classification():
        #     # 更新 role_dict，将 StringVar 转换为实际的角色值
        #     for track_id, role_var in role_dict.items():
        #         role_dict[track_id] = role_var.get()
        #     root.destroy()
        #
        # confirm_button = Button(root, text="确认分类", command=confirm_classification)
        # confirm_button.pack(pady=10)
        #
        # # 运行窗口，阻塞直到窗口关闭
        # root.mainloop()

        return role_dict

    def predict_video(self, video_file='', camera_id=1,video_output_path=''):
        task_id=video_output_path.split('/')[-1]
        video_out_name = 'mot_output.mp4'
        if camera_id != -1:
            capture = cv2.VideoCapture(camera_id)
        else:
            capture = cv2.VideoCapture(video_file)
            video_out_name = os.path.split(video_file)[-1].split('.')[0] + '_anno.mp4'
        # Get Video info : resolution, fps, frame count
        width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fps = int(capture.get(cv2.CAP_PROP_FPS))
        frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
        print("fps: %d, frame_count: %d" % (fps, frame_count))

        if not os.path.exists(self.output_dir):
            os.makedirs(self.output_dir)
        out_path = os.path.join(video_output_path, video_out_name)
        video_format = 'mp4v'
        fourcc = cv2.VideoWriter_fourcc(*video_format)
        writer = cv2.VideoWriter(out_path, fourcc, fps, (width, height))

        frame_id = 0
        timer = MOTTimer()
        results = defaultdict(list)  # support single class and multi classes
        num_classes = self.num_classes
        data_type = 'mcmot' if num_classes > 1 else 'mot'
        ids2names = self.pred_config.labels

        center_traj = None
        entrance = None
        records = None
        if self.draw_center_traj:
            center_traj = [{} for i in range(num_classes)]
        if num_classes == 1:
            id_set = set()
            interval_id_set = set()
            in_id_list = list()
            out_id_list = list()
            prev_center = dict()
            records = list()
            if self.do_entrance_counting or self.do_break_in_counting:
                if self.region_type == 'horizontal':
                    entrance = [0, height / 2., width, height / 2.]
                elif self.region_type == 'vertical':
                    entrance = [width / 2, 0., width / 2, height]
                elif self.region_type == 'custom':
                    entrance = []
                    assert len(
                        self.region_polygon
                    ) % 2 == 0, "region_polygon should be pairs of coords points when do break_in counting."
                    for i in range(0, len(self.region_polygon), 2):
                        entrance.append([
                            self.region_polygon[i], self.region_polygon[i + 1]
                        ])
                    entrance.append([width, height])
                else:
                    raise ValueError("region_type:{} is not supported.".format(
                        self.region_type))

        video_fps = fps
        current_frame = 1
        # while (1):
        for _ in tqdm(range(frame_count), desc="Processsing frame", unit="frame"):
            ret, frame = capture.read()
            if not ret:
                break
            task_manager.update_progress(task_id,current_frame,frame_count,"processing")
            current_frame += 1
            # if frame_id % 10 == 0:
            #     print('Tracking frame: %d' % (frame_id))
            timer.tic()
            mot_skip_frame_num = self.skip_frame_num
            reuse_det_result = False
            if mot_skip_frame_num > 1 and frame_id > 0 and frame_id % mot_skip_frame_num > 0:
                reuse_det_result = True
            seq_name = video_out_name.split('.')[0]
            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            mot_results = self.predict_image(
                [frame_rgb],
                visual=False,
                seq_name=seq_name,
                reuse_det_result=reuse_det_result)
            timer.toc()

            online_tlwhs, online_scores, online_ids = mot_results[0]
            for cls_id in range(num_classes):
                results[cls_id].append(
                    (frame_id + 1, online_tlwhs[cls_id], online_scores[cls_id],
                     online_ids[cls_id]))

            # NOTE: just implement flow statistic for single class
            if num_classes == 1:
                result = (frame_id + 1, online_tlwhs[0], online_scores[0],
                          online_ids[0])
                statistic = flow_statistic(
                    result,
                    self.secs_interval,
                    self.do_entrance_counting,
                    self.do_break_in_counting,
                    self.region_type,
                    video_fps,
                    entrance,
                    id_set,
                    interval_id_set,
                    in_id_list,
                    out_id_list,
                    prev_center,
                    records,
                    data_type,
                    ids2names=self.pred_config.labels)
                records = statistic['records']

            # 检查是否有新的trackID出现
            for track_id in online_ids[0]:
                if track_id in self.ignored_tracks:
                    # 如果该trackID被标记为“抛弃”，则跳过
                    print(f"TrackID {track_id} is ignored.")
                    continue
                if track_id in self.track_mapping:
                    # 如果该trackID有映射关系，则更新为映射后的trackID
                    mapped_track_id = self.track_mapping[track_id]
                    idx = online_ids[0].index(track_id)
                    online_ids[0][idx] = mapped_track_id
                    continue
                if track_id not in self.history and frame_id != 0:  # 排除第0帧
                    # 找到该trackID的边界框
                    idx = online_ids[0].index(track_id)
                    tlwh = online_tlwhs[0][idx]
                    x1, y1, w, h = map(int, tlwh)
                    # 查询 `taskId` 对应的原始视频路径
                    task = get_task(self.db, self.task_id)
                    # 计算原始视频的帧和target_image
                    x1 = x1 - task['margin']
                    y1 = y1 - task['margin']
                    x2, y2 = x1 + w, y1 + h
                    # 检查边界框是否有效
                    w = max(0, w)
                    h = max(0, h)
                    x1 = max(0, x1)
                    y1 = max(0, y1)
                    x2 = min(frame.shape[1], x2)
                    y2 = min(frame.shape[0], y2)
                    if w > 0 and h > 0 and x1 >= 0 and y1 >= 0 and x2 <= frame.shape[1] and y2 <= frame.shape[0]:
                        # 截取目标图像
                        target_image = frame[y1:y2, x1:x2]
                        video_path = task['videoPath']
                        cap_raw = cv2.VideoCapture(video_path)
                        if not cap_raw.isOpened():
                            raise HTTPException(status_code=500, detail="Failed to open video")
                        total_frames = int(cap_raw.get(cv2.CAP_PROP_FRAME_COUNT))
                        if frame_id < 0 or frame_id >= total_frames:
                            raise HTTPException(status_code=400,
                                                detail=f"Frame number out of range (0-{total_frames - 1})")
                        cap_raw.set(cv2.CAP_PROP_POS_FRAMES, frame_id)
                        ret_raw, frame_raw = cap_raw.read()
                        cap_raw.release()
                        target_image = frame_raw[y1:y2, x1:x2]

                        # 记录需要标注的信息
                        if self.if_mark:
                            self.write_annotation_data(track_id, target_image, frame, frame_id, tlwh)
                        self.history[track_id]=(frame_id,target_image)#将新角色加入history
                    else:
                        print(f"Warning: Invalid bounding box for new TrackID {track_id}. Skipping.")

            #
            # #保存历史角色的切片图像
            # for i,(track_id,(first_frame,image)) in enumerate(self.history.items(),start=0):
            #     if image is None or image.size==0:
            #         print(f"Warning: History TrackID {track_id} has an empty image. Skipping display.")
            #         continue
            #     image_pil = Image.fromarray(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))
            #     #切片图像保存到self.output目录下，名字为"{track_id}_frame{first_frame}.jpg"
            #     image_pil.save(os.path.join(self.output_dir,f"{track_id}_frame{first_frame}.jpg"))


            # 更新trackID映射
            updated_online_ids = []
            for track_id in online_ids[0]:
                if track_id in self.track_mapping:
                    updated_online_ids.append(self.track_mapping[track_id])
                else:
                    updated_online_ids.append(track_id)
            online_ids[0] = updated_online_ids

            fps = 1. / timer.duration
            im = plot_tracking_dict(
                frame,
                num_classes,
                online_tlwhs,
                online_ids,
                online_scores,
                frame_id=frame_id,
                fps=fps,
                ids2names=ids2names,
                do_entrance_counting=self.do_entrance_counting,
                entrance=entrance,
                records=records,
                center_traj=center_traj)

            writer.write(im)
            if camera_id != -1:
                cv2.imshow('Mask Detection', im)
                if cv2.waitKey(1) & 0xFF == ord('q'):
                    break
            frame_id += 1


        # 对所有历史人物进行分类
        role_dict = self.classify_historical_roles(self.history)
        print("Historical roles classified.")
        print(role_dict)
        # 保存清洗后的数据
        if self.save_mot_txts:
            # 清洗results，根据映射关系和history保留有效角色
            cleaned_results = defaultdict(list)
            for cls_id in results:
                for frame_id, online_tlwhs, online_scores, online_ids in results[cls_id]:
                    cleaned_online_tlwhs = []
                    cleaned_online_scores = []
                    cleaned_online_ids = []
                    for i, track_id in enumerate(online_ids):
                        if track_id in self.ignored_tracks:
                            # 如果该trackID被标记为“抛弃”，则跳过
                            continue
                        if track_id in self.track_mapping:
                            # 如果该trackID有映射关系，则更新为映射后的trackID
                            mapped_track_id = self.track_mapping[track_id]
                            if mapped_track_id in self.history:
                                cleaned_online_tlwhs.append(online_tlwhs[i])
                                cleaned_online_scores.append(online_scores[i])
                                cleaned_online_ids.append(mapped_track_id)
                        elif track_id in self.history:
                            # 如果该trackID在history中，则保留
                            cleaned_online_tlwhs.append(online_tlwhs[i])
                            cleaned_online_scores.append(online_scores[i])
                            cleaned_online_ids.append(track_id)
                    if cleaned_online_ids:  # 如果该帧有有效角色，则添加到cleaned_results
                        cleaned_results[cls_id].append(
                            (frame_id, cleaned_online_tlwhs, cleaned_online_scores, cleaned_online_ids))

            # 保存清洗后的results
            cleaned_result_filename = os.path.join(
                self.output_dir, video_out_name.split('.')[-2] + '_cleaned.txt')
            write_mot_results(cleaned_result_filename, cleaned_results, data_type, num_classes, role_dict)
            print(f"Cleaned results saved in {cleaned_result_filename}")

            # 保存原始的results（如果需要）
            original_result_filename = os.path.join(
                self.output_dir, video_out_name.split('.')[-2] + '.txt')
            write_mot_results(original_result_filename, results, data_type, num_classes, role_dict)
            print(f"Original results saved in {original_result_filename}")

            # 如果只有单类别，保存流量统计信息
            if num_classes == 1:
                result_filename = os.path.join(
                    self.output_dir,
                    video_out_name.split('.')[-2] + '_flow_statistic.txt')
                with open(result_filename, 'w') as f:
                    for line in records:
                        f.write(line)
                print(f"Flow statistic saved in {result_filename}")


        writer.release()

    from tkinter import Canvas, Scrollbar


    def write_annotation_data(self, track_id, target_image, frame, frame_id, tlwh):
        """
        记录需要标注的信息，并存储图像
        """
        # 创建目录
        Path(self.imgs_storage_path).mkdir(parents=True, exist_ok=True)
        Path(self.data_storage_path).mkdir(parents=True, exist_ok=True)
        # 目标图片 & 帧图片文件名
        target_image_filename = f"frame_{frame_id}_track_{track_id}.jpg"
        frame_filename = f"frame_{frame_id}.jpg"
        # 图片存储路径
        target_image_path = os.path.join(self.imgs_storage_path, target_image_filename)
        frame_path = os.path.join(self.imgs_storage_path, frame_filename)
        # 保存目标图像和原始帧
        cv2.imwrite(target_image_path, target_image)
        cv2.imwrite(frame_path, frame)
        # JSON 文件路径
        annotation_file = os.path.join(self.data_storage_path, "need_annotation.json")
        # 如果 JSON 文件不存在，创建默认结构
        if not os.path.exists(annotation_file):
            annotation_data = {"total_annotations": 0, "current_key": 0, "annotations": {}}
        else:
            with open(annotation_file, "r", encoding="utf-8") as file:
                annotation_data = json.load(file)
        # 计算新标注项的 key
        annotation_key = str(annotation_data["total_annotations"])
        # 将 NumPy 数组转换为列表
        tlwh_list = tlwh.tolist() if isinstance(tlwh, np.ndarray) else tlwh
        # 记录新的标注项
        annotation_data["annotations"][annotation_key] = {
            "frame_id": frame_id,
            "track_id": track_id,
            "tlwh": tlwh_list,
            "frame_path": frame_path,
            "target_image_path": target_image_path,
            "status": "pending"  # 记录为未标注状态
        }
        # 更新总标注数
        annotation_data["total_annotations"] += 1
        # 保存到 JSON 文件
        with open(annotation_file, "w", encoding="utf-8") as file:
            json.dump(annotation_data, file, indent=4)

        # 存入数据库
        create_annotation(
            self.db,
            task_id=self.task_id,
            frame_id=frame_id,
            track_id=track_id,
            tlwh=tlwh_list,
            frame_path=frame_path,
            target_image_path=target_image_path
        )

def parse_cleaned_txt(txt_file):
    """
    解析清洗后的txt文件，生成cleaned_results。

    Args:
        txt_file (str): 清洗后的txt文件路径。

    Returns:
        dict: 清洗后的结果，格式为 {cls_id: [(frame_id, online_tlwhs, online_scores, online_ids)]}。
    """
    # txt_file = os.path.join(self.output_dir, txt_file)
    cleaned_results = defaultdict(list)
    role_dict = {}  # 存储 track_id 对应的角色名称

    with open(txt_file, 'r') as f:
        for line in f:
            # 解析每一行数据
            data = line.strip().split(',')
            frame_id = int(data[0])  # 帧ID
            track_id = int(data[1])  # 目标ID
            x1 = float(data[2])  # 边界框左上角x坐标
            y1 = float(data[3])  # 边界框左上角y坐标
            w = float(data[4])  # 边界框宽度
            h = float(data[5])  # 边界框高度
            score = float(data[6])  # 置信度
            role = data[-1]  # 角色名称
            role_dict[track_id] = role

            # 将边界框转换为tlwh格式
            tlwh = [x1, y1, w, h]

            # 将数据添加到cleaned_results中
            cls_id = 0  # 假设只有一个类别
            cleaned_results[cls_id].append((frame_id, [tlwh], [score], [track_id]))

    return cleaned_results, role_dict


from collections import defaultdict

def filter_duplicate_ids(cleaned_results):
    """
    过滤每一帧中重复的track_id，只保留最高score的track_id，保持原来的track_id不变。

    Args:
        cleaned_results (dict): 清洗后的结果，格式为 {cls_id: [(frame_id, online_tlwhs, online_scores, online_ids)]}。

    Returns:
        dict: 过滤后的结果，格式与cleaned_results相同，但每帧只保留最高score的track_id。
    """
    filtered_results = defaultdict(list)

    for cls_id in cleaned_results:
        frame_dict = defaultdict(list)

        # 按帧分组
        for result in cleaned_results[cls_id]:
            frame_id = result[0]
            frame_dict[frame_id].append(result)

        # 处理每一帧数据
        for frame_id, frame_data in frame_dict.items():
            # 按score从高到低排序
            sorted_frame_data = sorted(frame_data, key=lambda x: x[2][0], reverse=True)

            # 只保留每个track_id最高score的记录
            track_id_set = set()
            for data in sorted_frame_data:
                track_id = data[3][0]
                if track_id not in track_id_set:
                    # 直接保留原始 track_id
                    filtered_results[cls_id].append(data)
                    track_id_set.add(track_id)

    return filtered_results


def fill_missing_frames(filtered_results):
    """
    补帧：按照帧数对数据进行分类，如果某个track_id在当前帧中缺失，则用上一帧的数据填补。

    Args:
        filtered_results (defaultdict): 过滤后的结果，格式为 {cls_id: [(frame_id, online_tlwhs, online_scores, online_ids, role_str)]}。

    Returns:
        tuple: (filled_results, role_dict)，补帧后的结果和更新后的role_dict。
    """
    filled_results = defaultdict(list)

    for cls_id in filtered_results:
        # 按frame_id排序
        sorted_results = sorted(filtered_results[cls_id], key=lambda x: x[0])

        # 用于存储每一帧的track_id及其对应的数据
        frame_data = defaultdict(list)
        for result in sorted_results:
            frame_id, online_tlwhs, online_scores, online_ids = result
            frame_data[frame_id].append((online_tlwhs, online_scores, online_ids))

        # 获取所有帧的ID
        frame_ids = sorted(frame_data.keys())
        if not frame_ids:
            continue

        # 用于存储上一帧的track_id及其对应的数据
        prev_track_data = {}

        for frame_id in frame_ids:
            current_frame_data = frame_data[frame_id]
            current_track_ids = set()
            filled_frame_data = []

            # 处理当前帧的数据
            for data in current_frame_data:
                online_tlwhs, online_scores, online_ids = data
                filled_frame_data.append((online_tlwhs, online_scores, online_ids))
                for track_id in online_ids:
                    current_track_ids.add(track_id)
                    # 更新当前帧的track_id数据
                    prev_track_data[track_id] = (online_tlwhs, online_scores)

            # 检查是否有缺失的track_id
            for track_id in prev_track_data:
                if track_id not in current_track_ids:
                    # 如果缺失，则用上一帧的数据填补
                    prev_tlwhs, prev_scores = prev_track_data[track_id]
                    filled_frame_data.append((prev_tlwhs, prev_scores, [track_id]))

            # 将填补后的数据添加到filled_results中
            for data in filled_frame_data:
                online_tlwhs, online_scores, online_ids = data
                filled_results[cls_id].append((frame_id, online_tlwhs, online_scores, online_ids))

    return filled_results


def run_mot_jde_inference(model_dir, video_file=None, camera_id=-1, device='CPU', run_mode='paddle', output_dir='output', save_mot_txts=True, if_mark=False,task_id="",**kwargs):
    """
    执行 MOT JDE 推理并返回 clean.txt 的保存路径。

    Args:
        model_dir (str): 模型目录路径。
        video_file (str): 视频文件路径，如果为 None，则使用摄像头。
        camera_id (int): 摄像头 ID，默认为 -1（使用视频文件）。
        device (str): 设备类型，默认为 'CPU'。
        run_mode (str): 运行模式，默认为 'paddle'。
        output_dir (str): 输出目录，默认为 'output'。
        save_mot_txts (bool): 是否保存 MOT 结果，默认为 True。
        **kwargs: 其他可选参数，传递给 JDE_Detector。

    Returns:
        str: clean.txt 文件的保存路径。
    """

    # 初始化检测器
    detector = JDE_Detector(
        model_dir,
        tracker_config=None,
        device=device,
        run_mode=run_mode,
        batch_size=1,
        output_dir=output_dir,
        save_mot_txts=save_mot_txts,
        if_mark=if_mark,
        task_id=task_id,
        **kwargs
    )


    # 使用 split 方法
    video_name = output_dir.split('/')[-1]
    video_output_path = settings.result_path("videos", video_name)

    # 预测视频或摄像头流
    if video_file is not None or camera_id != -1:
        detector.predict_video(video_file, camera_id,video_output_path)
    else:
        raise ValueError("Either video_file or camera_id must be provided.")

    # 返回 clean.txt 的保存路径
    video_out_name = (os.path.split(video_file)[-1] if video_file else 'mot_output.mp4') + 'anno'
    cleaned_result_filename = os.path.join(output_dir, video_out_name.split('.')[-2] + '_anno_cleaned.txt')
    filled_result_filename = os.path.join(output_dir, video_out_name.split('.')[-2] + '_anno_filled.txt')

    # 解析清洗后的txt文件
    cleaned_results, role_dict = parse_cleaned_txt(cleaned_result_filename)

    # 过滤每一帧中重复的track_id，只保留最高score的track_id
    filtered_results = filter_duplicate_ids(cleaned_results)

    filled_results = fill_missing_frames(filtered_results)


    if save_mot_txts:
        # 保存过滤后的结果
        write_mot_results(cleaned_result_filename, filtered_results, 'mot', detector.num_classes, role_dict)
        write_mot_results(filled_result_filename, filled_results, 'mot', detector.num_classes, role_dict)


    return cleaned_result_filename

def clean_filter_fill_save(cleaned_result_filename):
    filled_result_filename = cleaned_result_filename.replace('_cleaned.txt', '_filled.txt')
    # 解析清洗后的txt文件
    cleaned_results, role_dict = parse_cleaned_txt(cleaned_result_filename)

    # 过滤每一帧中重复的track_id，只保留最高score的track_id
    filtered_results = filter_duplicate_ids(cleaned_results)

    filled_results = fill_missing_frames(filtered_results)

    # 保存过滤后的结果
    write_mot_results(cleaned_result_filename, filtered_results, 'mot', 1, role_dict)
    write_mot_results(filled_result_filename, filled_results, 'mot', 1, role_dict)


    return cleaned_result_filename


def generate_annotated_video(task_id: str, input_video_path: str, filled_anno_file: str = None):
    """
    读取标注文件，将轨迹信息绘制到视频上，并保存新的标注视频。
    """
    data_storage_path = settings.result_path("data", task_id)
    video_storage_path = settings.result_path("videos", task_id)
    if filled_anno_file is None:
        filled_anno_file = os.path.join(data_storage_path, "cropped_anno_filled.txt")
    else:
        filled_anno_file = os.path.join(data_storage_path, filled_anno_file)
    output_video_path = os.path.join(video_storage_path, "result.mp4")

    # 确保文件存在
    if not os.path.exists(filled_anno_file):
        raise FileNotFoundError(f"❌ {filled_anno_file} not found.")
    if not os.path.exists(input_video_path):
        raise FileNotFoundError(f"❌ Input video file not found: {input_video_path}")

    # 读取标注信息
    annotations = {}
    with open(filled_anno_file, "r", encoding="utf-8") as f:
        for line in f.readlines():
            parts = line.strip().split(",")
            # 解析数据
            frame_id = int(parts[0])
            track_id = str(parts[1])
            x, y, w, h = map(float, parts[2:6])  # 这里解析为 float
            x = int(x)
            y = int(y)
            w = int(w)
            h = int(h)

            # 记录每一帧的标注
            if frame_id not in annotations:
                annotations[frame_id] = []
            annotations[frame_id].append((track_id, (x, y, w, h)))

    # 打开视频
    cap = cv2.VideoCapture(input_video_path)
    frame_width, frame_height = int(cap.get(3)), int(cap.get(4))
    fps = int(cap.get(cv2.CAP_PROP_FPS))
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

    # 定义输出视频编码器
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    out = cv2.VideoWriter(output_video_path, fourcc, fps, (frame_width, frame_height))

    print(f"[INFO] 开始处理视频: {input_video_path}")
    print(f"总帧数: {total_frames}, FPS: {fps}")

    frame_idx = 0
    while cap.isOpened():
        ret, frame = cap.read()
        if not ret:
            break  # 视频结束

        frame_idx += 1
        if frame_idx in annotations:
            for track_id, (x, y, w, h) in annotations[frame_idx]:
                # 画框
                color = (0, 255, 0)  # 绿色
                cv2.rectangle(frame, (x, y), (x + w, y + h), color, 2)

                # 显示 track_id
                text = f"ID: {track_id}"
                cv2.putText(frame, text, (x, y - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)

        out.write(frame)  # 写入视频

    cap.release()
    out.release()
    print(f"[OK] 标注视频生成成功: {output_video_path}")

if __name__ == '__main__':
    # paddle.enable_static()
    # parser = argsparser()
    # FLAGS = parser.parse_args()
    # print_arguments(FLAGS)
    # FLAGS.device = FLAGS.device.upper()
    # assert FLAGS.device in ['CPU', 'GPU', 'XPU', 'NPU'
    #                         ], "device should be CPU, GPU, NPU or XPU"
    #
    # main()

    clean_txt_path = run_mot_jde_inference(
        model_dir='output_inference/fairmot_hrnetv2_w18_dlafpn_30e_576x320',
        video_file='cut3.mp4',
        device='GPU',
        threshold=0.001,
        save_mot_txts=True
    )

    # 打印 clean.txt 的保存路径
    print(f"Clean result saved at: {clean_txt_path}")
