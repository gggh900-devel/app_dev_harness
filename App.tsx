import {Picker} from '@react-native-picker/picker';
import {
  errorCodes,
  isErrorWithCode,
  keepLocalCopy,
  pick,
  types,
  type DocumentPickerResponse,
} from '@react-native-documents/picker';
import {FFmpegKit, ReturnCode} from 'ffmpeg-kit-react-native';
import RNFS from 'react-native-fs';
import {launchImageLibrary} from 'react-native-image-picker';
import {useRef, useState} from 'react';
import {
  Alert,
  Clipboard,
  FlatList,
  Platform,
  SafeAreaView,
  ScrollView,
  StatusBar,
  StyleSheet,
  Text,
  TouchableOpacity,
  useColorScheme,
  View,
} from 'react-native';
import {getAiFallbackDescription, resolveSongInfoDaisyChain} from './src/av-modules/daisy-chain-resolver';
import type {SongIdentification, SongMetadataQuery} from './src/av-modules/types';

type ConversionTarget =
  | 'audio-mp3'
  | 'audio-aac'
  | 'audio-wav'
  | 'video-mp4'
  | 'video-mov';

const CONVERSION_TARGETS: ConversionTarget[] = [
  'audio-mp3',
  'audio-aac',
  'audio-wav',
  'video-mp4',
  'video-mov',
];

type QueuedMedia = {
  id: string;
  uri: string;
  name: string;
  mimeType: string | null;
  size: number | null;
  status: 'queued' | 'running' | 'done' | 'failed';
  identifiedArtist?: string;
  identifiedSong?: string;
  identificationMethod?: string;
  identificationUsedAi?: boolean;
  identificationConfidence?: number;
  outputFileName?: string;
  outputPath?: string;
};

const MAX_SYSTEM_CONCURRENCY = Platform.OS === 'android' ? 4 : 2;
const TARGET_MIME_BY_FORMAT: Record<ConversionTarget, string> = {
  'audio-mp3': 'audio/mpeg',
  'audio-aac': 'audio/aac',
  'audio-wav': 'audio/wav',
  'video-mp4': 'video/mp4',
  'video-mov': 'video/quicktime',
};

const FFMPEG_ARGS_BY_FORMAT: Record<ConversionTarget, string> = {
  'audio-mp3': '-vn -c:a libmp3lame -q:a 2',
  'audio-aac': '-vn -c:a aac -b:a 192k',
  'audio-wav': '-vn -c:a pcm_s16le',
  'video-mp4': '-c:v libx264 -c:a aac -movflags +faststart',
  'video-mov': '-c:v libx264 -c:a aac -f mov',
};

function App() {
  const isDarkMode = useColorScheme() === 'dark';
  const [queuedMedia, setQueuedMedia] = useState<QueuedMedia[]>([]);
  const [selectedIndex, setSelectedIndex] = useState<number>(0);
  const [allowMultiSelection, setAllowMultiSelection] = useState<boolean>(true);
  const [concurrency, setConcurrency] = useState<number>(1);
  const [useAiNaming, setUseAiNaming] = useState<boolean>(false);
  const [targetFormat, setTargetFormat] = useState<ConversionTarget>('audio-mp3');
  const [statusMessage, setStatusMessage] = useState('Idle');
  const [isConverting, setIsConverting] = useState<boolean>(false);
  const [isPaused, setIsPaused] = useState<boolean>(false);
  const [progressPercent, setProgressPercent] = useState<number>(0);
  const [progressFileName, setProgressFileName] = useState<string>('');
  const [conversionReport, setConversionReport] = useState<{
    succeeded: string[];
    failed: Array<{name: string; reason: string}>;
  } | null>(null);
  const pausedRef = useRef<boolean>(false);

  const showResultAlert = (
    title: string,
    message: string,
    level: 'success' | 'error' = 'success',
  ) => {
    const full = `${title}\n\n${message}`;
    if (level === 'error') {
      console.error(full);
    } else {
      console.log(full);
    }
    Alert.alert(title, message, [
      {
        text: 'Copy',
        onPress: () => Clipboard.setString(full),
      },
      {text: 'OK'},
    ]);
  };

  const currentItem = queuedMedia[selectedIndex];

  const normalizeSelection = (pickedItems: DocumentPickerResponse[]): QueuedMedia[] => {
    return pickedItems.map(item => ({
      id: item.uri,
      uri: item.uri,
      name: item.name ?? 'Unnamed media',
      mimeType: item.type,
      size: item.size,
      status: 'queued',
    }));
  };

  const onBrowseMedia = async () => {
    try {
      const pickedItems = await pick({
        allowMultiSelection,
        type: [types.audio, types.video],
      });

      const normalizedItems = normalizeSelection(pickedItems);
      setQueuedMedia(prev => {
        const existingByUri = new Map(prev.map(item => [item.uri, item]));
        normalizedItems.forEach(item => existingByUri.set(item.uri, item));
        return Array.from(existingByUri.values());
      });
      setSelectedIndex(0);
      setStatusMessage(
        `${normalizedItems.length} file(s) added to queue (${allowMultiSelection ? 'multi' : 'single'}-select)`,
      );
    } catch (error) {
      if (isErrorWithCode(error) && error.code === errorCodes.OPERATION_CANCELED) {
        return;
      }
      Alert.alert('Select file failed', 'Unable to read selected media file.');
    }
  };

  const onPickFromPhotos = async () => {
    const result = await launchImageLibrary({
      mediaType: 'mixed',
      selectionLimit: allowMultiSelection ? 0 : 1,
    });
    if (result.didCancel) {
      return;
    }
    if (result.errorCode) {
      Alert.alert('Photos pick failed', result.errorMessage ?? result.errorCode);
      return;
    }
    const assets = result.assets ?? [];
    if (assets.length === 0) {
      return;
    }
    const normalizedItems = assets
      .filter(asset => asset.uri)
      .map(asset => ({
        id: asset.uri!,
        uri: asset.uri!,
        name: asset.fileName ?? 'Unnamed media',
        mimeType: asset.type ?? null,
        size: asset.fileSize ?? null,
        status: 'queued' as const,
      }));
    setQueuedMedia(prev => {
      const existingByUri = new Map(prev.map(item => [item.uri, item]));
      normalizedItems.forEach(item => existingByUri.set(item.uri, item));
      return Array.from(existingByUri.values());
    });
    setSelectedIndex(0);
    setStatusMessage(
      `${normalizedItems.length} file(s) added from Photos (${allowMultiSelection ? 'multi' : 'single'}-select)`,
    );
  };

  const removeQueuedItem = (id: string) => {
    setQueuedMedia(prev => {
      const next = prev.filter(item => item.id !== id);
      if (next.length === 0) {
        setSelectedIndex(0);
      } else if (selectedIndex >= next.length) {
        setSelectedIndex(next.length - 1);
      }
      return next;
    });
  };

  const clearQueue = () => {
    setQueuedMedia([]);
    setSelectedIndex(0);
    setStatusMessage('Queue cleared');
  };

  const resolveLocalInputPath = async (item: QueuedMedia): Promise<string> => {
    const toFsPath = (uri: string) => {
      const withoutScheme = uri.replace(/^file:\/\//, '');
      try {
        return decodeURIComponent(withoutScheme);
      } catch {
        return withoutScheme;
      }
    };

    if (item.uri.startsWith('file://') || item.uri.startsWith('/')) {
      return toFsPath(item.uri);
    }

    try {
      const localCopies = await keepLocalCopy({
        files: [{uri: item.uri, fileName: item.name}],
        destination: 'cachesDirectory',
      });
      const localCopy = localCopies[0];
      if (localCopy.status === 'success') {
        return toFsPath(localCopy.localUri);
      }
    } catch {
      // Fall through to RNFS copy for Photos / gallery URIs.
    }

    const safeName = (item.name || 'convert_input').replace(/[\/\\?%*:|"<>]/g, '_');
    const destPath = `${RNFS.CachesDirectoryPath}/${safeName}`;
    await RNFS.copyFile(item.uri, destPath);
    return destPath;
  };

  const convertOne = async (
    item: QueuedMedia,
    outputFileName: string,
    metadata?: {artistName?: string; songName?: string},
  ) => {
    const inputPath = await resolveLocalInputPath(item);
    const outputDirectory =
      Platform.OS === 'android'
        ? `${RNFS.ExternalStorageDirectoryPath}/Music/LuminaMMConvTmp`
        : RNFS.DocumentDirectoryPath;

    if (Platform.OS === 'android') {
      await RNFS.mkdir(outputDirectory);
    }

    const outputPath = `${outputDirectory}/${outputFileName}`;
    const args = FFMPEG_ARGS_BY_FORMAT[targetFormat];
    const metadataArgs =
      Platform.OS === 'android' && metadata?.artistName && metadata.songName
        ? ` -metadata artist="${metadata.artistName}" -metadata title="${metadata.songName}"`
        : '';
    const command = `-y -i "${inputPath}" ${args}${metadataArgs} "${outputPath}"`;

    const session = await FFmpegKit.execute(command);
    const returnCode = await session.getReturnCode();
    if (!ReturnCode.isSuccess(returnCode)) {
      const output = (await session.getOutput())?.trim();
      throw new Error(
        output
          ? `FFmpeg conversion failed.\n${output.slice(-500)}`
          : `FFmpeg conversion failed (code ${returnCode}).`,
      );
    }

    setQueuedMedia(prev =>
      prev.map(existing =>
        existing.id === item.id ? {...existing, outputPath} : existing,
      ),
    );
    return outputPath;
  };

  const setPausedState = (value: boolean) => {
    pausedRef.current = value;
    setIsPaused(value);
  };

  const togglePause = () => {
    if (!isConverting) {
      return;
    }
    const nextPaused = !pausedRef.current;
    setPausedState(nextPaused);
    setStatusMessage(nextPaused ? 'Pipeline paused' : 'Pipeline resumed');
  };

  const cycleConcurrency = () => {
    const cap = Math.max(1, Math.min(MAX_SYSTEM_CONCURRENCY, queuedMedia.length || 1));
    setConcurrency(prev => (prev >= cap ? 1 : prev + 1));
  };

  const resolveSongMetadataForItem = async (
    item: QueuedMedia,
  ): Promise<SongIdentification | null> => {
    const localPath = await resolveLocalInputPath(item);
    const query: SongMetadataQuery = {
      uri: item.uri,
      localPath,
      fileName: item.name,
      mimeType: item.mimeType,
      sizeBytes: item.size,
    };

    const result = await resolveSongInfoDaisyChain(query);
    if (!result) {
      return null;
    }

    setQueuedMedia(prev =>
      prev.map(existing =>
        existing.id === item.id
          ? {
              ...existing,
              identifiedArtist: result.artistName,
              identifiedSong: result.songName,
              identificationMethod: result.resolverName,
              identificationUsedAi: result.usedAi,
              identificationConfidence: result.confidence,
            }
          : existing,
      ),
    );

    return result;
  };

  const getTargetExtension = (format: ConversionTarget) => format.split('-')[1] ?? 'bin';

  const getSourceExtension = (fileName: string) => {
    const dot = fileName.lastIndexOf('.');
    if (dot < 0) {
      return '';
    }
    return fileName.slice(dot + 1).toLowerCase();
  };

  const getSourceBaseName = (fileName: string) => {
    const dot = fileName.lastIndexOf('.');
    if (dot < 0) {
      return fileName;
    }
    return fileName.slice(0, dot);
  };

  const sanitizeNameToken = (value: string) =>
    value
      .replace(/[^a-z0-9 ]/gi, '_')
      .replace(/\s+/g, '_')
      .replace(/_+/g, '_')
      .replace(/^_+|_+$/g, '');

  const isSameTypeConversion = (item: QueuedMedia, format: ConversionTarget) => {
    const targetExtension = getTargetExtension(format);
    const sourceExtension = getSourceExtension(item.name);
    if (sourceExtension && sourceExtension === targetExtension) {
      return true;
    }
    const targetMime = TARGET_MIME_BY_FORMAT[format];
    return Boolean(item.mimeType && targetMime && item.mimeType === targetMime);
  };

  const assignOutputFileName = async (item: QueuedMedia) => {
    const targetExtension = getTargetExtension(targetFormat);
    const sourceBaseName = sanitizeNameToken(getSourceBaseName(item.name)) || 'converted_file';

    let outputName = `${sourceBaseName}.${targetExtension}`;
    let aiNamed = false;
    let artistName: string | undefined;
    let songName: string | undefined;

    if (useAiNaming) {
      const resolved = await resolveSongMetadataForItem(item);
      if (resolved) {
        artistName = sanitizeNameToken(resolved.artistName) || 'UnknownArtist';
        songName = sanitizeNameToken(resolved.songName) || 'UnknownSong';
        outputName = `${artistName}_${songName}.${targetExtension}`;
        aiNamed = true;
      }
    }

    setQueuedMedia(prev =>
      prev.map(existing =>
        existing.id === item.id ? {...existing, outputFileName: outputName} : existing,
      ),
    );

    return {
      outputFileName: outputName,
      aiNamed,
      artistName,
      songName,
    };
  };

  const runPipeline = async (
    mode: 'foreground' | 'background',
    specificIds?: string[],
  ) => {
    if (queuedMedia.length === 0) {
      Alert.alert('No file selected', 'Please browse and pick media files first.');
      return;
    }
    if (isConverting) {
      Alert.alert('Conversion running', 'Please wait for current pipeline to finish.');
      return;
    }
    if (currentItem && isSameTypeConversion(currentItem, targetFormat)) {
      Alert.alert(
        'No conversion needed',
        'Selected target format matches source file type. Nothing to do.',
      );
      return;
    }

    const modeLabel = mode === 'background' ? 'Background' : 'Foreground';
    const targetItems = specificIds
      ? queuedMedia.filter(item => specificIds.includes(item.id))
      : queuedMedia;
    if (targetItems.length === 0) {
      Alert.alert('Nothing to process', 'No queued items matched the retry request.');
      return;
    }
    const effectiveConcurrency = Math.max(
      1,
      Math.min(concurrency, MAX_SYSTEM_CONCURRENCY, targetItems.length),
    );
    setPausedState(false);
    setIsConverting(true);
    if (Platform.OS === 'android') {
      setConversionReport(null);
    }
    setProgressPercent(0);
    setProgressFileName(targetItems[0]?.name ?? '');
    setQueuedMedia(prev =>
      prev.map(item =>
        targetItems.some(target => target.id === item.id)
          ? {...item, status: 'queued'}
          : item,
      ),
    );
    setStatusMessage(
      `${modeLabel} pipeline started (${targetItems.length} file(s), concurrency ${effectiveConcurrency}) -> ${targetFormat}${useAiNaming ? ' | AI naming ON' : ''}`,
    );

    const pending = [...targetItems];
    let runningCount = 0;
    let completed = 0;
    let aiOk = 0;
    let aiFail = 0;
    const succeeded: string[] = [];
    const failed: Array<{name: string; reason: string}> = [];

    await new Promise<void>(resolve => {
      const startNext = () => {
        while (runningCount < effectiveConcurrency && pending.length > 0) {
          if (pausedRef.current) {
            return;
          }
          const nextItem = pending.shift()!;
          runningCount += 1;
          setProgressFileName(nextItem.name);
          setQueuedMedia(prev =>
            prev.map(item =>
              item.id === nextItem.id ? {...item, status: 'running'} : item,
            ),
          );

          const runItem = async () => {
            if (isSameTypeConversion(nextItem, targetFormat)) {
              throw new Error('Source and target types are the same.');
            }

            const naming = await assignOutputFileName(nextItem);
            if (useAiNaming) {
              if (naming.aiNamed) {
                aiOk += 1;
              } else {
                aiFail += 1;
              }
            }
            const outputPath = await convertOne(
              nextItem,
              naming.outputFileName,
              naming,
            );
            return {
              outputFileName: naming.outputFileName,
              outputPath,
            };
          };

          runItem()
            .then(result => {
              setQueuedMedia(prev =>
                prev.map(item =>
                  item.id === nextItem.id ? {...item, status: 'done'} : item,
                ),
              );
              succeeded.push(result.outputFileName);
            })
            .catch((error: unknown) => {
              const reason =
                error instanceof Error ? error.message : String(error);
              setQueuedMedia(prev =>
                prev.map(item =>
                  item.id === nextItem.id ? {...item, status: 'failed'} : item,
                ),
              );
              failed.push({name: nextItem.name, reason});
              if (Platform.OS !== 'android') {
                showResultAlert(
                  'Conversion failed',
                  `${nextItem.name}\n\nReason: ${reason}`,
                  'error',
                );
              }
            })
            .finally(() => {
              runningCount -= 1;
              completed += 1;
              setProgressPercent(
                Math.round((completed / targetItems.length) * 100),
              );
              setStatusMessage(
                `${modeLabel} pipeline progress: ${completed}/${targetItems.length} -> ${targetFormat}`,
              );

              if (completed >= targetItems.length) {
                resolve();
                return;
              }
              startNext();
            });
        }
      };

      startNext();
      const pausePoll = setInterval(() => {
        if (!pausedRef.current && runningCount < effectiveConcurrency && pending.length > 0) {
          startNext();
        }
        if (completed >= targetItems.length) {
          clearInterval(pausePoll);
        }
      }, 250);
    });

    setIsConverting(false);
    setPausedState(false);
    setProgressFileName('');
    setStatusMessage(
      `${modeLabel} pipeline finished: ${targetItems.length}/${targetItems.length} -> ${targetFormat}`,
    );

    if (Platform.OS === 'android') {
      setConversionReport({
        succeeded: [...succeeded],
        failed: failed.map(item => ({name: item.name, reason: item.reason})),
      });
    } else {
      const aiLine = useAiNaming
        ? `song/singer name found OK/fail: ${aiOk}/${aiFail}\n\n`
        : '';
      if (failed.length === 0 && succeeded.length > 0) {
        showResultAlert(
          'Conversion successful',
          `${aiLine}Converted ${succeeded.length} file(s).\n\nOutput:\n${succeeded.join('\n')}`,
        );
      } else if (failed.length > 0 && succeeded.length > 0) {
        showResultAlert(
          'Conversion finished with errors',
          `${aiLine}Success (${succeeded.length}):\n${succeeded.join('\n')}\n\nFailed (${failed.length}):\n${failed
            .map(f => `${f.name}: ${f.reason}`)
            .join('\n')}`,
          'error',
        );
      } else if (failed.length > 0) {
        showResultAlert(
          'Conversion status',
          `${aiLine}conversion OK/fail: 0/${failed.length}`,
          'error',
        );
      }
    }
  };

  const retryFailed = () => {
    const failedIds = queuedMedia
      .filter(item => item.status === 'failed')
      .map(item => item.id);
    if (failedIds.length === 0) {
      Alert.alert('No failed items', 'There are no failed items to retry.');
      return;
    }
    runPipeline('foreground', failedIds).catch(() => {});
  };

  return (
    <SafeAreaView style={styles.safeArea}>
      <StatusBar barStyle={isDarkMode ? 'light-content' : 'dark-content'} />
      <ScrollView
        style={styles.container}
        contentContainerStyle={styles.scrollContent}
        keyboardShouldPersistTaps="handled">
        <Text style={styles.title}>Lumina Media Converter</Text>

        <Text style={styles.label}>Selected media</Text>
        <Text style={styles.value}>
          {queuedMedia.length === 0
            ? 'No file selected'
            : queuedMedia.length === 1
              ? queuedMedia[0].name
              : `${queuedMedia.length} files selected`}
        </Text>

        <TouchableOpacity
          style={styles.toggleButton}
          onPress={() => setAllowMultiSelection(prev => !prev)}>
          <Text style={styles.buttonText}>
            Selection mode: {allowMultiSelection ? 'multiple' : 'single'}
          </Text>
        </TouchableOpacity>

        <TouchableOpacity style={styles.primaryButton} onPress={onBrowseMedia}>
          <Text style={styles.buttonText}>Browse</Text>
        </TouchableOpacity>
        <TouchableOpacity style={styles.primaryButton} onPress={onPickFromPhotos}>
          <Text style={styles.buttonText}>Photos</Text>
        </TouchableOpacity>
        <TouchableOpacity
          style={styles.toggleButton}
          onPress={cycleConcurrency}
          disabled={isConverting}>
          <Text style={styles.buttonText}>
            Concurrency: {Math.max(1, Math.min(concurrency, MAX_SYSTEM_CONCURRENCY))}
            /{MAX_SYSTEM_CONCURRENCY}
          </Text>
        </TouchableOpacity>
        <TouchableOpacity
          style={styles.checkboxRow}
          onPress={() => setUseAiNaming(prev => !prev)}
          disabled={isConverting}>
          <View style={[styles.checkbox, useAiNaming && styles.checkboxChecked]}>
            {useAiNaming ? <Text style={styles.checkboxTick}>✓</Text> : null}
          </View>
          <Text style={styles.checkboxLabel}>
            Use AI to determine artist song name and name output file accordingly.
          </Text>
        </TouchableOpacity>
        <Text style={styles.checkboxHelp}>
          {useAiNaming
            ? `Enabled. ${getAiFallbackDescription()}`
            : 'Disabled. Enable audio-content recognition and automatic naming.'}
        </Text>

        <View style={styles.queueHeader}>
          <Text style={styles.label}>Queue ({queuedMedia.length})</Text>
          <View style={styles.queueActions}>
            <TouchableOpacity style={styles.smallWarnButton} onPress={retryFailed}>
              <Text style={styles.buttonText}>Retry failed</Text>
            </TouchableOpacity>
            <TouchableOpacity style={styles.smallButton} onPress={clearQueue}>
              <Text style={styles.buttonText}>Clear</Text>
            </TouchableOpacity>
          </View>
        </View>
        <FlatList
          data={queuedMedia}
          keyExtractor={item => item.id}
          style={styles.queueList}
          scrollEnabled={false}
          renderItem={({item, index}) => (
            <View style={[styles.queueItem, index === selectedIndex && styles.selectedQueueItem]}>
              <TouchableOpacity
                style={styles.queueTextWrap}
                onPress={() => setSelectedIndex(index)}>
                <Text style={styles.queueText}>{item.name}</Text>
                <Text style={styles.queueMeta}>
                  {item.mimeType ?? 'unknown'} | {item.size ?? 0} bytes | {item.status}
                </Text>
                {item.outputFileName ? (
                  <Text style={styles.queueMeta}>Output: {item.outputFileName}</Text>
                ) : null}
                {item.outputPath ? (
                  <Text style={styles.queueMeta}>Saved: {item.outputPath}</Text>
                ) : null}
                {item.identifiedArtist || item.identifiedSong ? (
                  <Text style={styles.queueMeta}>
                    ID: {item.identifiedArtist ?? 'UnknownArtist'} -{' '}
                    {item.identifiedSong ?? 'UnknownSong'} | via{' '}
                    {item.identificationMethod ?? 'n/a'} | AI:{' '}
                    {item.identificationUsedAi ? 'yes' : 'no'}
                  </Text>
                ) : null}
              </TouchableOpacity>
              {item.status === 'failed' ? (
                <TouchableOpacity
                  style={styles.smallWarnButton}
                  onPress={() => {
                    runPipeline('foreground', [item.id]).catch(() => {});
                  }}>
                  <Text style={styles.buttonText}>Retry</Text>
                </TouchableOpacity>
              ) : (
                <TouchableOpacity
                  style={styles.smallDangerButton}
                  onPress={() => removeQueuedItem(item.id)}>
                  <Text style={styles.buttonText}>X</Text>
                </TouchableOpacity>
              )}
            </View>
          )}
          ListEmptyComponent={<Text style={styles.value}>No files queued yet.</Text>}
        />

        <Text style={styles.label}>Conversion format</Text>
        <View style={styles.pickerContainer}>
          <Picker
            selectedValue={targetFormat}
            enabled={!isConverting}
            onValueChange={(value: ConversionTarget) => setTargetFormat(value)}>
            {CONVERSION_TARGETS.map(option => (
              <Picker.Item key={option} label={option} value={option} />
            ))}
          </Picker>
        </View>

        <TouchableOpacity
          style={styles.primaryButton}
          disabled={isConverting}
          onPress={() => {
            runPipeline('foreground').catch(() => {});
          }}>
          <Text style={styles.buttonText}>Convert</Text>
        </TouchableOpacity>
        <TouchableOpacity
          style={[styles.primaryButton, styles.pauseButton]}
          disabled={!isConverting}
          onPress={togglePause}>
          <Text style={styles.buttonText}>{isPaused ? 'Resume' : 'Pause'}</Text>
        </TouchableOpacity>

        <TouchableOpacity
          style={[styles.primaryButton, styles.secondaryButton]}
          disabled={isConverting}
          onPress={() => {
            runPipeline('background').catch(() => {});
          }}>
          <Text style={styles.buttonText}>Background Convert</Text>
        </TouchableOpacity>

        {isConverting || progressPercent > 0 ? (
          <View style={styles.progressBox}>
            <Text style={styles.progressText}>
              {progressPercent}% — {progressFileName || 'Preparing…'}
            </Text>
            <View style={styles.progressTrack}>
              <View
                style={[styles.progressFill, {width: `${progressPercent}%`}]}
              />
            </View>
          </View>
        ) : null}

        <Text style={styles.status}>Status: {statusMessage}</Text>
        {Platform.OS === 'android' && conversionReport ? (
          <View style={styles.conversionReportBox}>
            <View style={styles.conversionReportHeader}>
              <Text style={styles.label}>Conversion status</Text>
              <TouchableOpacity
                style={styles.smallButton}
                onPress={() => setConversionReport(null)}>
                <Text style={styles.buttonText}>Close</Text>
              </TouchableOpacity>
            </View>
            <Text style={styles.conversionReportText} selectable>
              {`Successful (${conversionReport.succeeded.length}):\n${
                conversionReport.succeeded.join('\n') || '(none)'
              }\n\nUnsuccessful (${conversionReport.failed.length}):\n${
                conversionReport.failed
                  .map(item => `${item.name}: ${item.reason}`)
                  .join('\n') || '(none)'
              }`}
            </Text>
          </View>
        ) : null}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safeArea: {
    flex: 1,
    backgroundColor: '#0f172a',
  },
  container: {
    flex: 1,
  },
  scrollContent: {
    padding: 20,
    paddingBottom: 40,
    gap: 12,
  },
  title: {
    fontSize: 24,
    fontWeight: '700',
    color: '#f8fafc',
    marginBottom: 6,
  },
  label: {
    fontSize: 14,
    fontWeight: '600',
    color: '#cbd5e1',
  },
  value: {
    color: '#e2e8f0',
  },
  pickerContainer: {
    backgroundColor: '#e2e8f0',
    borderRadius: 8,
    overflow: 'hidden',
  },
  toggleButton: {
    backgroundColor: '#1d4ed8',
    paddingVertical: 10,
    borderRadius: 8,
    alignItems: 'center',
  },
  primaryButton: {
    backgroundColor: '#2563eb',
    paddingVertical: 12,
    borderRadius: 8,
    alignItems: 'center',
  },
  secondaryButton: {
    backgroundColor: '#0ea5e9',
  },
  pauseButton: {
    backgroundColor: '#f59e0b',
  },
  buttonText: {
    color: '#ffffff',
    fontWeight: '600',
  },
  queueHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  queueActions: {
    flexDirection: 'row',
    gap: 8,
  },
  queueList: {
  },
  queueItem: {
    backgroundColor: '#1e293b',
    borderRadius: 8,
    padding: 8,
    marginBottom: 6,
    flexDirection: 'row',
    alignItems: 'center',
  },
  selectedQueueItem: {
    borderWidth: 1,
    borderColor: '#38bdf8',
  },
  queueTextWrap: {
    flex: 1,
  },
  queueText: {
    color: '#f8fafc',
    fontWeight: '600',
  },
  queueMeta: {
    color: '#94a3b8',
    fontSize: 12,
  },
  smallButton: {
    backgroundColor: '#334155',
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: 6,
  },
  smallDangerButton: {
    backgroundColor: '#b91c1c',
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: 6,
    marginLeft: 8,
  },
  smallWarnButton: {
    backgroundColor: '#d97706',
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: 6,
    marginLeft: 8,
  },
  checkboxRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
  },
  checkbox: {
    width: 22,
    height: 22,
    borderRadius: 4,
    borderWidth: 2,
    borderColor: '#94a3b8',
    justifyContent: 'center',
    alignItems: 'center',
    backgroundColor: '#0f172a',
  },
  checkboxChecked: {
    backgroundColor: '#16a34a',
    borderColor: '#16a34a',
  },
  checkboxTick: {
    color: '#ffffff',
    fontWeight: '700',
    fontSize: 14,
  },
  checkboxLabel: {
    color: '#e2e8f0',
    flex: 1,
    fontSize: 13,
  },
  checkboxHelp: {
    color: '#94a3b8',
    fontSize: 12,
    marginTop: -6,
  },
  status: {
    marginTop: 8,
    color: '#f8fafc',
  },
  progressBox: {
    marginTop: 4,
    gap: 6,
  },
  progressText: {
    color: '#e2e8f0',
    fontSize: 13,
  },
  progressTrack: {
    height: 8,
    borderRadius: 4,
    backgroundColor: '#334155',
    overflow: 'hidden',
  },
  progressFill: {
    height: 8,
    backgroundColor: '#38bdf8',
  },
  conversionReportBox: {
    marginTop: 8,
    backgroundColor: '#1e293b',
    borderRadius: 8,
    padding: 12,
    gap: 8,
  },
  conversionReportHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  conversionReportText: {
    color: '#e2e8f0',
    fontSize: 13,
  },
});

export default App;
